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
