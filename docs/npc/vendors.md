# Vendors: Skyrim's and Starfield's (research, 2026-12-04)

Owner: "first, check how Starfield's vendors work", before containers ("then figure out how vendors work in skyrim
and actual dialogue menu and then how the do not delete vendor chests work, whether that's the same method starfield
uses"). Read from Skyrim.esm / Starfield.esm and their script archives with fo4sf.packages (FACT / CONT / REFR / SCEN
subrecords), a GRUP walk for each topic's INFOs, fo4sf.bsa (Skyrim - Misc.bsa: every scripts	if__*.pex searched for
ShowBarterMenu) and fo4sf.ba2 (Starfield - Misc.ba2). One-off reads; no tool committed.

## The short answer
Both games use the same three pieces. **Verified** for both unless marked:
1. **A vendor faction** (FACT with DATA flag 0x4000 "vendor"; 0x8000 is set on most as well) that the merchant NPC is
   in. It holds:
   - `VENC`: the placed container reference that is the vendor's stock (the "do not delete" chest);
   - `VEND`: a form list of item keywords the vendor buys and sells (Skyrim VendorItemsBlacksmith /
     VendorItemsMiscLucan / VendorItemsInnkeeper; Starfield VendorItemsMisc / VendorItemsFood);
   - `VENV` (12 bytes): open hour (u16), close hour (u16), radius, then flags bytes (buys stolen, buys / sells
     everything not in the list, buys non-stolen). The radius is a u32 in Skyrim units (Warmaiden's: 600) and a float
     in Starfield (Manaaki: 20.0; **supported** that it is metres);
   - `PLVD`: where the vendor must be to trade (Skyrim type 0 near a reference / 1 in a cell);
   - optional conditions (`CITC` + `CTDA`), e.g. Skyrim's spouse vendors.
2. **The stock container**: an ordinary CONT reference, persistent, set to respawn (CONT DATA 0x02), holding the
   vendor's leveled lists. Nobody opens it; the barter menu shows its contents plus the vendor's own inventory.
   - Skyrim: a real chest model hidden out of reach, in the shop's cell (MerchantWhiterunBannerdMareChest in the
     Bannered Mare, 57 units under the floor; RiverwoodTraderMerchantContainer in the Riverwood Trader) or in another
     cell entirely (the spouse vendors' chests in Markarth's Vlindrel Hall). Its CNTO holds many lists and loose
     items (MerchantRiverwoodTraderChest: 18 lists, 6 books, a potion, an armour; MerchantRiverwoodSleepingGiantChest:
     the inn's food and drink, salt, VendorGoldInn).
   - Starfield: the same, but the base's model is the editor's invisible marker
     (`Markers\EditorMarkers\containermarker.nif`) and its CNTO is one leveled list made for that vendor
     (Vendor_City_NA_ApexElectronicsContainer -> LLC_Vendor_City_NA_ApexElectronicsContainer). The references sit in
     the shop's own cell (CityNewAtlantisWell, CityAkilaCityStonerootInn, CityCydoniaMainLevel), persistent (REFR flag
     0x400; 0x02000000 is set as well, unresolved what it means), some owned (XOWN).
   - So "do not delete" is just that: the chest is a persistent placed reference the faction points at. Deleting or
     disabling it empties the vendor. Same method in both games.
3. **The trade line in dialogue** calls `ShowBarterMenu` on the speaker:
   - Skyrim: one shared topic, `OfferServicesTopic` (DialogueGeneric), 33 responses. The generic one is conditioned on
     GetInFaction JobMerchantFaction == 1; its fragment (TIF__0007F6BC) calls akSpeaker.ShowBarterMenu(). 44 fragments
     in Skyrim call it (also CWMerchants, Winterhold College, a few world encounters).
   - Starfield: per-vendor scenes (109 named ..._TL01_Vendor and the like, e.g. AkilaCity_Aggie_TL01_Vendor in
     DialogueFCAkilaCity). The NPC's answer lines carry the attached script `VendorInfoScript` (not a fragment;
     `scripts/vendorinfoscript.pex` in Starfield - Misc.ba2). On the line's end it waits for the menu pause, takes the
     player's dialogue target and calls ShowBarterMenu (**supported**: read from the script's string table:
     OnEnd, GetPlayer, GetDialogueTarget, IsGameMenuPaused, Wait, ShowBarterMenu; the order is not decompiled).
     ShipVendorInfoScript / LISTShipVendorInfoScript do the same for ship services.

## What it means for the conversion
- Factions: we already make S2S_<Skyrim faction> copies that our NPCs join (ownership, 2026-11-30). A vendor faction
  copy gets the vendor flag, VENV (hours as they are, radius x 1/70 to metres: **unresolved** whether Starfield
  reads metres), PLVD, and VENC pointing at our placed copy of the Skyrim merchant chest.
- The chest: Skyrim's merchant chests are already in our cell exports as Container references (the Bannered Mare's,
  the Riverwood Trader's ...). They become CONT references like every other container (the containers step), made
  persistent, left where Skyrim put them. Their leveled lists need converting like any container's, so vendors come
  after (or with) the containers step, and the full weapon / armour lists matter here.
- VEND: Skyrim's VendorItems* lists hold Skyrim keywords (VendorItemFood, VendorItemWeapon ...). Starfield has
  keywords of its own (VendorFood, VendorDrink, VendorItemChems, VendorItemKey ...). Our converted items carry their
  donor's Starfield keywords, so the simplest correct mapping is Skyrim list -> a Starfield VendorItems* list of the
  same trade, or "buys everything not in the list" until the keywords are mapped.
- Dialogue: our NPCs have greetings only (voice-pipeline.md); there is no player choice to trade. Starfield needs a
  player line whose NPC answer carries VendorInfoScript (a vanilla script; no Papyrus of ours needed). **Unresolved:**
  whether a plain topic-based player choice (Skyrim's way) shows in Starfield's dialogue menu, or whether it has to be
  a scene with a player dialogue action, as Starfield's own vendors use. That is the first thing to test in game.
- Gold: Skyrim's vendor gold (VendorGoldInn, VendorGoldApothecary leveled lists of Gold001) -> Starfield credits.

## How Starfield's vendor scene is built (verified, Starfield.esm, 2026-12-04)
Read with Mutagen 0.55.0-alpha.67 (Starfield.esm overlay) for AkilaCity_Aggie_TL01_Vendor (SCEN 003CB231, quest
DialogueFCAkilaCity 0022342E, quest DATA flags 0x10011, priority 15):
- Scene flags 0x2814; two phases; actors: alias 40 (Aggie, a reference alias naming her unique actor) and -2 (the
  player), both flags NoCommandState, behaviour flags 266. One condition: GetIsAliasRef 40 == 1 on the subject.
  Nothing else in Starfield.esm points at the scene (who_refs, all records): **supported hypothesis** that the dialogue
  menu offers any such scene whose condition passes for the person spoken to (the 0x2000 / 0x800 flag bits, unresolved
  which).
- Action 1 (phase 0): alias -2, topic 003CB226, one INFO, the player's line ("I'd like to see what you've got.").
- Action 2 (phase 1): alias 40, topic 003CB225, five random INFOs (flag 2), each with the attached VendorInfoScript
  (VMAD version 6, object format 2, flags Local, no properties) and emotion keyword 000C8670.
- Both topics: category Scene, subtype CustomScene, priority 50, no branch.
- Starfield's "top-level" DLBR topics (SQ_Hotelier_Branch and the others) are NPC lines the game or scripts say, an
  info group INFO (flags 0x300, the conditions) and its random lines: not player choices.

## The one-vendor test (2026-12-04, owner: "Test one vendor first")
PluginSpike `VENDORS` (riverwood_doors.ps1 `-Vendors tools\owner\vendor_test_lucan.json`) builds Lucan Valerius
(Riverwood Trader) as the scene above:
- faction S2S_ServicesRiverwoodRiverwoodTrader (his Skyrim vendor faction 0005A665; he joins it as any faction of
  ours): vendor flag, VENC = our container, hours 0-24 for the test (Skyrim's: 7-20), no VEND list with "buys / sells
  everything not in the list";
- the container: a copy of Vendor_PD_GeneralGoodsContainer01 (0015D3C3: invisible marker, respawns, Starfield's
  general-goods leveled list) at Skyrim's RiverwoodTraderMerchantContainer (00078C0B), persistent, in place of the
  static chest we placed there before;
- quest S2S_Vendors (flags 0x10011, priority 15): alias 0 = Lucan's placed reference (forced reference; the vanilla
  ones name a unique actor), scene S2S_Vendor_LucanValerius_TL01 with the player's "What have you got for trade?" and
  Lucan's "Take a look." (silent: no voice file yet), VendorInfoScript on his line.
What to check in game: talk to Lucan; the line shows among the choices; choosing it opens the barter menu with
Starfield's general goods. If the line does not show: the scene start is the open question above.

### Result in game (2026-12-04, owner's screenshots): **verified**
- Talking to Lucan, "What have you got for trade?" shows as a choice under his greeting; choosing it, Lucan's "Take a
  look." shows as a subtitle (no audio: no voice file) and the barter menu opens: vendor credits 1500, 133 Starfield
  general goods (weapons, ammo, a spacesuit, aid, resources). So a scene built as Starfield's vendor scenes (flags
  0x2814, GetIsAliasRef condition, player line then the NPC's line with VendorInfoScript) is offered by the dialogue
  menu with nothing else pointing at it.
- Still Starfield's: the stock (the template's leveled list) and the silent answer.

### Lucan's line in Skyrim (Skyrim.esm, Skyrim - Voices_en0.bsa)
He has no barter line of his own: OfferServicesTopic's shared merchant lines, conditioned on GetInFaction
JobMerchantFaction (+ JobMiscFaction for the general goods ones), voiced per voice type. His (MaleSlyCynical) are all in
the voice archive: 0007F6BC "Take a look." and the general-goods 000806A4 / 000A963D / 000A963E
(dialoguege_offerservicesto_<INFO>_1.fuz). Note: actors.json has him at rank -1 in JobMerchantFaction / JobMiscFaction
(**unresolved**: whether a quest script raises it in Skyrim; our trade scene does not depend on it).

## Lucan's answer in his own voice (2026-12-04, owner: "he doesn't actually say 'take a look'")
- The answers are his four Skyrim merchant lines (random, the last Random End as vanilla: ENAM 0x22): 0007F6BC
  "Take a look.", 000806A4, 000A963D, 000A963E (tools\owner\vendor_test_lucan.json: text + skyrim_info, and
  skyrim_voice_type MaleSlyCynical).
- Audio: `skyrim_voice.py --npc LucanValerius --info 7F6BC --info 806A4 --info A963D --info A963E --out
  C:\Modding\work\voice_vendors` with --ffmpeg / --wwise / --lips (the greetings' chain; --info is new: only the INFOs
  named, any topic, past the story checks). Its own --out folder, so the greetings' lines.json is not overwritten.
- PluginSpike (VENDOR_VOICE = that folder; riverwood_doors.ps1 -VendorVoice, default C:\Modding\work\voice_vendors):
  each answer's .wem / .ffxanim copied to `sound\voice\fo4port.esm\<the NPC's Starfield voice type>\<id>.wem`, id =
  the INFO's FormID without its plugin byte, written to the response's TRDA (as npc_voice.py does for greetings).
  Lucan's voice type is the face plugin's S2S_MaleSlyCynical_LucanValerius.
- Install: deploy_starfield.py packs staging\sound into "FO4Port - Voices_en.ba2", uncompressed (vanilla's
  SFBGS050 - Voices_en.ba2: 10,271 .wem, none compressed; its .ffxanim are in SFBGS050 - Main.ba2, also uncompressed;
  ours sit next to the .wem). Built and installed 2026-12-04: 4 .wem + 4 .ffxanim, TRDA ids 0000128E / 1290 / 1291 /
  1292 match the file names (read back from Data).
- **Supported hypothesis**, to check in game: that the game loads "<plugin> - Voices_en.ba2" for a plugin of ours as
  it does for the DLCs, and that the voice folder is the INFO's plugin (FO4Port.esm) though the voice type is
  S2SFaceTest.esm's. If he stays silent: the files loose in Data\Sound\Voice\FO4Port.esm\... tell the two apart.
- **Verified in game (2026-12-04, owner: "He speaks"):** Lucan speaks his answer. So a plugin of ours gets its
  "<plugin> - Voices_en.ba2" loaded like the DLCs', and the voice folder is the INFO's plugin (fo4port.esm) even with a
  voice type from another plugin (S2SFaceTest.esm).

## Stock: the Skyrim merchant chest (2026-12-04, owner: "Yes, stock next")
- `scripts/interior/vendor_stock.py` walks each vendor's merchant chest (the reference's base CONT, its CNTO) and every
  leveled list under it (LVLI: LVLD chance none, LVLF flags, LVLO level / item / count) to the items. Lucan's
  MerchantRiverwoodTraderChest: 26 entries, 133 lists, 538 items: ALCH 34, MISC 43 (pelts, gems, ingots, clutter,
  Gold001), BOOK 6 (spell tomes), SLGM 10, and left out WEAP 30, ARMO 410 (mostly enchanted variants), AMMO 4, LIGH 1.
- The interior batch (`--stock-from <vendors json>`, riverwood_doors.ps1 with -Vendors and -Items) adds the items'
  models to the conversion and writes stock.json; make_items.py makes the items as the placed ones (a donor copy, our
  model with the donor's physics body; books and soul gems as clutter, MISC) and copies the stock into items.json.
- PluginSpike rebuilds the lists as Starfield LVLI (S2S_<EditorID>): Starfield's LVLI flags 0x1 / 0x2 / 0x4 are
  Skyrim's (Mutagen: CalculateFromAllLevels..., CalculateForEachItemInCount, UseAll; Skyrim's 0x8 dropped), chance
  none in percent in both (vanilla LL_Loot_Legendary_* 75 / 95). Skyrim's gold becomes Starfield's Credits (00000F;
  Starfield's vendor stock lists hold credits the same way, LL_Vendor_Credits_GeneralAndOutfitter: Credits x5000).
  Entries whose item was not made are left out, lists left empty with them. The vendor container's items are the
  chest's entries.
- First build (2026-12-04): 85 of 93 items made; the container holds 12 of the chest's 26 entries through 22 lists.
  Not made: the six spell tomes and the horse hide, skinned NIFs (BSTriShape + NiSkinPartition, hinged covers / a
  ragdoll) that the converter fails on ("no triangle geometry", as 21 models of the towns): a converter fix of its own.
  Weapons, armour, jewellery, arrows, torches wait for equipping.
- Prices: the items are copies of Starfield donors, which first kept the donor's value and weight. Decided by the owner
  (2026-12-04, "Yes, Skyrim prices"): every item copy, placed or stock, takes Skyrim's value and weight (items.json
  skyrim_value / skyrim_weight; PluginSpike ItemBase), Skyrim's gold 1:1 as credits, as the vendor's 750 already is.
- **Verified in game (2026-12-04, owner's screenshot):** Lucan's barter menu shows his Skyrim goods (Charcoal, Clothes
  Iron, soul gems, hides, Iron Ore, Kettle ... with their Skyrim models) and 750 vendor credits, Skyrim's
  VendorGoldMisc. The prices are the donors' and make no sense: Cow Hide 0 (donor Artifact_ETA; Skyrim 10), Deer Hide
  655 (AncientBranch01; Skyrim 10), Clothes Iron 655 (HopeTech_TrophyPlate01A; Skyrim 7), Grand Soul Gem 140
  (Deskfan01; Skyrim 200).

## All vendors (2026-12-04, owner: "Can we add all of that for all vendors in riverwood and whiterun, we'll need to adjust for open and close hours as well")
- **Who:** `scripts/npc/vendors.py` reads Skyrim.esm for the build's NPCs. A vendor is in a vendor faction (FACT DATA
  0x4000) at rank >= 0 whose faction has a chest (VENC) and hours (VENV start != end). Left out: the followers'
  CurrentFollowerFaction (no chest) and WhiterunBanneredMareFaction (0-0, though it names Belethor's chest).
  riverwood_doors.ps1 runs it on its own (with -Items and NPCs, no -Vendors; -NoVendors for none) into
  `<work>\vendors.json`, and whiterun_interiors.ps1 passes through.
- **Answers:** Skyrim's OfferServicesTopic lines whose conditions pass for the NPC (skyrimdialog.verdict).
  - Each line needs JobMerchantFaction and a job faction, e.g. innkeeper, blacksmith, apothecary, fletcher, misc or
    spells.
  - DialogueGeneric's quest conditions count too: GetIsVoiceType DefaultNPCVoiceTypes. Its function 700 == 0 is not
    modelled and is left out.
  - GetOffersServicesNow (function 255: the shop's hours and place) is left out, because the hours become the
    scene's.
  - Of the passing lines, only the ones with a voice file for the NPC's voice type are kept.
  - An NPC with none gets no trade line, as in Skyrim.
  - Lucan's four come out the same as the hand-picked test.
- **Voice:** one skyrim_voice.py run for all vendors, `--info NPC:HEX`, so each converts only its own answers. Same
  chain as before (ffmpeg, Wwise, lips), into -VendorVoice; lines already converted are reused.
- **Found (2026-12-04, verified from Skyrim.esm):**
  - Riverwood: Orgnar (inn, 0-23), Alvor (smith, 0-24), Lucan and Camilla (the Trader, 7-20; one faction and chest).
  - Whiterun: Carlotta and Anoriath (stalls), Fralia (jewels), Belethor (general goods), Ulfberth and Adrianne
    (Warmaiden's), Arcadia and Ahlam (Arcadia's Cauldron), Hulda and Saadia (the Bannered Mare), Elrindir (the
    Drunken Huntsman), Farengar (spells) and Eorlund (the Skyforge, 0-23). Most shops are 8-20; the inns and
    Farengar are 0-24.
  - Adrianne trades for two factions with one chest: Warmaiden's 8-20 and the forge outside 6-20; her scene is open
    6-20.
  - Ysolda is in Belethor's faction but no OfferServicesTopic line passes for her (no job faction). **Unresolved:**
    whether she trades in Skyrim through a line of her own.
- **One container per chest:** shared by the NPCs and factions that name it (`CONT:vendor:<chest>`,
  S2S_VendorChest_<Skyrim chest EditorID>).
  - Chests outside the converted interiors are placed persistent in the vendor's own cell, 10 m under the vendor's
    spot: Carlotta's, Anoriath's and Fralia's in WhiterunWorld, Eorlund's, and Alvor's in Tamriel's persistent cell.
  - Starfield's vendor containers are persistent references nobody reaches. **Supported hypothesis** that where they
    stand does not matter; checked in game with Carlotta / Alvor.
- **Hours:**
  - Skyrim: the trade line shows only while GetOffersServicesNow holds.
  - Starfield (verified from Starfield.esm, 2026-12-04): all 146 vendor factions are 0-24 (two 0-0), and only 5 scenes
    use GetOffersServicesNow (e.g. DialogueRedMile_Sati_TL_Vendor).
  - So each vendor's trade scene gets GetCurrentTime conditions: hour >= open AND hour < close, or an OR past midnight;
    0-24 gets none. The factions keep Skyrim's hours in VENV too.
  - **To check in game:** Lucan offers trade at 10:00 and not at 21:00 (wait an hour or two in game, or
    `set gamehour to 21`).
- The quest is S2S_Vendors_<plugin>, one per plugin, so Riverwood's and Whiterun's never share an EditorID.
- **Verified in game (2026-12-04, owner's screenshots):** Adrianne at her outdoor forge offers the trade line, answers
  in her voice ("The finest weapons and armor.") and opens Warmaiden's stock (ingots, ore, leather, charcoal) at
  Skyrim's prices with 1114 vendor credits. Not yet seen: a closed shop (the hours) and an outdoor chest (Carlotta,
  Alvor).
