# Small talk: the NPCs' generic dialogue (2026-12-04)

Owner: "add the actual dialogue menu to NPCs, nothing tied to quests but generic ones", then "Yes, one NPC first".

## What Skyrim has (survey, Skyrim.esm, 2026-12-04)
- A player question is a top-level dialogue branch (DLBR, DNAM flag 0x1). Its starting topic (SNAM) holds the
  player's line (DIAL FULL, in Skyrim_English.strings) and the NPC's answers (INFO). An answer is one INFO with
  several responses (TRDT number, NAM1 text in the .dlstrings); one voice file each, `<voice type>\<INFO>_<n>`.
- Of 3,061 branches, 2,117 are top-level.
- For the 70 Riverwood / Whiterun NPCs, about 85 pass at the start of a new game (skyrimdialog.verdict). By quest:
  - DialogueWhiterun 48 and DialogueRiverwood_Revised 6: the towns' own small talk;
  - quest starts left out: C00, DA01Intro, T03, MS13, MG01, DarkBrotherhood, MS05Start;
  - services, a step of their own: DialogueFollower, DialogueTrainers.
- Many answers lead to further choices (INFO TCLT): Adrianne's sword ("I'll do it." / "Another time, maybe."),
  Proventus's history then districts. Left out until follow-up choices are worked out.
- **Known false positives**, to filter before the whole-town step: Vignar "What are your top priorities as the new
  Jarl?", Brill "the change in government", Adrianne's "with the Stormcloaks in charge" (that one drops, on function
  606 with WhiterunLocation). They hang on civil-war state the start-of-game check does not see.

## How Starfield voices a multi-line answer (verified, Starfield.esm, 2026-12-04)
All 11,564 INFOs with more than one response have a distinct TRDA sound ID per response, and none has the INFO's own
FormID as its first. The IDs look arbitrary (COM_Quest_Barrett_Q02 INFO 005A7B: 0081A2EF, 00BC3487, 000330C1). So each
line gets its own file `sound\voice\<plugin>\<voice type>\<id>.wem`. Ours: the INFO's FormID for the first line and a
FormID of the plugin's own (no record) for each further one.

## The one-NPC test: Adrianne, "What can you tell me about Whiterun?"
- `scripts/npc/small_talk.py` keeps the NPC's plain questions:
  - a top-level branch of a town dialogue quest;
  - an answer of hers (GetIsID / her voice type) that passes;
  - no follow-up choice, and a player line with text.
- `--topic` narrows it to the test's one: DialogueWhiterunAdrianneTopicsBranch1Topic, INFO 000CAB80, four voiced
  lines ("Hmph. Plenty." ... Jorrvaskr).
- Her other topics stay out: the Stormcloak one (civil war), the sword (follow-up choices and a quest of sorts).
- The audio goes through skyrim_voice.py --info NPC:HEX into -TalkVoice (C:\Modding\work\voice_talk), as the vendors'.
- PluginSpike `TALK` builds each question as the vendors' trade line, without VendorInfoScript:
  - quest S2S_Talk_<plugin>; scene S2S_Talk_<npc>_<topic>, flags 0x2814;
  - GetIsAliasRef condition on the NPC's placed reference;
  - the player's line, then her answer: one INFO with the four responses in order, each its own voice ID.
- Build: `tools\owner\whiterun_interiors.ps1 -TalkNpc AdrianneAvenicci -TalkTopic
  DialogueWhiterunAdrianneTopicsBranch1Topic` (riverwood_doors.ps1 options; the generated talk.json stays in the work
  folder, no Skyrim text in git).
- **To check in game:**
  - Talking to Adrianne, the question shows next to "What have you got for trade?".
  - Choosing it plays her four lines in order, voiced, with lip sync.
  - Unresolved: whether the dialogue then returns to her choices or ends.
