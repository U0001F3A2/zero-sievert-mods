# Field Scrap (ZERO Sievert mod)

Better scrapping during a raid, once the game allows it (Forge level 3): one click, a gun's parts and
rounds come back, or its parts are scrapped with it, and the scrap fills part-filled stacks first.

## Use

During a raid (or anywhere outside the hideout), with the Forge at level 3 or more:

1. Open the inventory. Right-click an item in your bag, quick slots, weapon slots, worn armor or
   headset, or in any crate, cache, body or ground bag you have open. Every item the hideout's Scrap works on has a **Scrap**
   row; items it doesn't (keys, valuables, containers, backpacks, scrap itself) have none.
2. Pick **Scrap**. It is gone at once, without a question; the scrap (and a gun's parts) is in
   your bag: "Scrapped AK-74: +69 Scrap weapon, and its 2 parts back. 30 rounds left there."

- **Forge:** below level 3 there is no Scrap row in a raid, as in the game (see Options).
- **Amount:** what the game gives in a raid: half the hideout amount, three quarters with the Forge at
  level 4. A stack is scrapped whole. The most one scrap gives is 999.
- **Parts and rounds (guns only):** every part on the gun comes back, the gun's default parts (stock, magazine, ...)
  too, and the rounds loaded in it. Data other mods keep on a part (Quality of Life's Protect, ...)
  comes back with it.
- **Rounds:** with a body, crate or ground bag open they stay in it: onto stacks of the same, else in free cells. With
  nothing open, no room there, or another mod's own window, they come to your bag.
- **Scrap with parts (guns only):** a second row. The gun and every part on it are scrapped in one go,
  each part for what it gives when scrapped on its own. A part that
  can't be scrapped comes back.
- **Scrap all:** a button under what is in an open body, crate or ground bag. Take what you want first, then click it twice
  ("Scrap 12?"): everything left with a Scrap row is scrapped, guns with their parts, then the rounds and other ammo.
  Left alone: items marked with Quality of Life's Protect or favorites, items you track, quest items, and what wasn't searched
  when it asked. A gun's attachments of that kind come to your bag. If the scrap doesn't fit in your bag, the rest stays. Another click while it runs stops it. Solo and co-op host only.
- **Stacking:** scrap and returned rounds go onto part-filled stacks in the bag and quick slots first, then
  into new ones. An item scrapped from the bag may use the cells it leaves. If the scrap still doesn't
  fit, nothing happens ("Not enough room in your bag").
- **Leftovers:** parts and rounds that don't fit are kept by the mod and put in your bag when there
  is room and the inventory is closed. They belong to that raid: extract and you get them in the
  hideout; die, or quit the raid, and they are gone with it (quitting puts the gun back anyway).
- **Not scrapped:** a stack of guns (split it first), an item marked protected (Quality of Life's
  Protect), a trader's stock and the trade tables. While a trader is open, items in weapon slots
  can't be taken: move them to your bag.
- **Co-op:** the host and solo players scrap anywhere; a guest scraps only items it carries (bag,
  quick slots, weapon slots, worn armor, headset and backpack). To scrap a crate's item as a guest,
  move it to your bag first.
- **Other mods' items:** an item another mod makes scrappable during a raid gets the row in the next
  raid.
- **Prologue:** leftovers made in the prologue raid are dropped (the game reports no extraction
  there). The scrap itself always goes straight to your bag.
- **Languages:** English, Korean, Simplified and Traditional Chinese, following the game's setting (the Vanilla Korean
  Translation Revision mod's Korean too). The log is always English.
- **Hideout:** the mod's Scrap is taken away and the game's own Scrap (with its popup) works as always.

## Options

Both are off at first; then the mod keeps to the game's own rules.

- **No Forge needed:** scrap in raids at any Forge level.
- **100% scrap:** a raid gives the full hideout amount. The mod works it out itself and checks its sum against the
  game's on every scrap; if they ever differ (a game update), you get the game's raid amount and the log says so.

Click them on the title screen's **Extras** page; a message shows the new state. They are kept on your PC for all
saves. In co-op the host's choice counts for everyone, and the host can also change them in Server Settings.

If the mod can't find the game's scrap functions or its item list (a game update), it adds no
Scrap rows and says "Field Scrap is off: ..." once; the game's own Scrap is still there.

## Install

Copy `mod/` to `<game>/Mods/Field Scrap/` and enable **Field Scrap** in the game's mod manager.

## First test in the game

The mod logs to `%LOCALAPPDATA%\ZERO_Sievert\mod_logs\field_scrap.log` (with `FS_PROBE` on).

1. With the Forge below level 3: no Scrap row in a raid; the log says `the Forge is below level 3`.
2. At level 3, the log has `loaded v0.7.0`, `probe: rounds can stay in a container: 1`, `probe: inventory_add_item found: 1` and `Scrap row on N items`.
3. Scrap a gun with a scope from a crate: one click, no popup; the scope is in your bag and the rounds
   are in the crate. Close and open it: they are still there.
4. With a part-filled stack of that scrap in the bag, scrap again: the stack grows, on screen too, and the
   counts are still right after closing and opening the inventory.
5. Fill the bag, then scrap a gun in it: the scrap lands in the gun's cells.
6. **Scrap with parts** on a gun with a scope: weapon and material scrap, no scope.
   **Scrap all** on a body: one click asks, the second scraps; take one thing out first and mark another as favorite to see it stay.
7. In the hideout, Scrap opens the game's own "Scrap item?" popup.
8. Co-op: as a guest, Scrap on a crate's item is refused; on your own it works.
9. On the title screen, open Extras and click both options. In a raid with the Forge below level 3, a gun gives the hideout amount;
   restart the game and the buttons still say ON.

## Development

- `tools/fsmock.py`: a model of the game parts the mod touches (scrap code ported from the game's
  bytecode, the Mod API calls, the GML interface). `tools/catspeak.py` runs the real `init.script`.
- `python -B -m unittest discover -s tests` (each test runs with and without short-circuit `and`/`or`,
  plus 300 random runs with drags, the inventory opened and closed, then extraction, that check
  every taken item comes back as exactly its scrap, and a gun also its parts and rounds).
- `python tools/make_icon.py` writes `mod/icon.png`.
