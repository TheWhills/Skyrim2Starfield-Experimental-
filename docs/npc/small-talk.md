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

### Result in game (2026-12-04, owner's screenshots): **verified**
- Talking to Adrianne at her forge outside, the dialogue opens with her Skyrim greeting ("I don't claim to be the best
  blacksmith in Whiterun ...").
- Both questions show, "What have you got for trade?" and "What can you tell me about Whiterun?".
- Choosing the second plays her four lines in Skyrim's order, voiced, her mouth moving with each: "Hmph. Plenty.",
  Dragonsreach, "prosperous enough", Jorrvaskr.
- The dialogue then returns to her two questions: a scene of ours ends back in the NPC's choices.
- So several scenes for one NPC from two quests of ours (S2S_Vendors_ / S2S_Talk_) show side by side, and a
  multi-response answer with one sound ID per line plays in order.
- Her trade line still works next to it: "The finest weapons and armor.", then the barter menu with Warmaiden's Skyrim
  stock at Skyrim's prices (Charcoal 2, Corundum Ingot 40, Iron Ingot 7, Iron Ore 2, Leather 10, Leather Strips 3,
  Steel Ingot 20) and 1114 vendor credits. That is the stock container in the Warmaiden's interior, reached from her
  outdoor forge.

## Every NPC in both towns (2026-12-04, owner: "start small talk")
- riverwood_doors.ps1 (and whiterun_interiors.ps1 through it) runs small_talk.py for every NPC of the build by
  default; -TalkNpc narrows it, -NoTalk turns it off.
- Dry run before the build (Skyrim.esm, the towns' actors.json): Riverwood 5 topics for 4 NPCs (Orgnar's rumour,
  Alvor and Gerdur on Riverwood, Gerdur's supplies, Lucan's spells); Whiterun 29 for 17. Every answer is voiced.
- **The story lines found (verified, Skyrim.esm):** the false positives listed above hung on GetInFaction:
  - Vignar's two Jarl lines: JobJarlFaction; Brill's "change in government": JobStewardFaction; Balgruuf's "Where are
    your children?": GovExiled;
  - each NPC holds that faction at rank -1, and skyrimdialog counted any listed rank as a member.
- Rank -1 alone does not decide it:
  - every jarl and steward holds the job at -1, Balgruuf and Proventus included, whose lines play from the start;
  - merchants hold their job at -1 too (Belethor, Lucan, Ulfberth: JobMerchantFaction -1), and their trade lines need
    it.
  - What separates the two sides is GovRuling: 0 for the sitting jarls and stewards (Balgruuf, Proventus, Ulfric,
    Korir, Laila, Igmund ...), -1 for their civil-war replacements (Vignar, Brill, Brunwulf, Kraldar ...).
- **Rule (skyrimdialog.evaluate; a supported hypothesis: the civil war's setup hands the jobs over at run time):**
  - GovRuling / GovExiled at -1: not a member;
  - JobJarlFaction / JobStewardFaction at -1: a member only with GovRuling >= 0;
  - every other faction: any listed rank, as before.
- Effect:
  - small talk: exactly those four lines drop;
  - vendors.py's answers for both towns are unchanged, line for line.
- Also left out: an answer that reads a quest script's variable (GetVMQuestVariable). Farengar's "Are you the only
  wizard in Whiterun?" leads into a delivery job for Arcadia.
- Uthgerd's "Sounds like you've got a grudge.", Ysolda's "You mentioned trading caravans?" and Carlotta's question
  have no condition besides the speaker, so Skyrim offers them at any time too. Ysolda's refers back to her greeting.
- Build (2026-12-04): Riverwood 5 scenes, Whiterun 29; 101 lines, every one voiced. Not yet seen in game.
