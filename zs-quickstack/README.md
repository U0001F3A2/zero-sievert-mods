# Quick Stack · ZERO Sievert

**Press F10 in the bunker with your inventory closed.** Quick Stack puts backpack loot
into your personal stash: beside what you already have of it, or on the first tab with room. To
choose where an item goes, keep one stack of it on that tab.

1. It fills matching containers first (scrap boxes, ammo packs, medical boxes), on any tab.
   The game puts no limit on them; Quick Stack stops at 99,999. A full one counts as a full
   stack: the rest goes to loose stacks and free space, on the container's own tab first.
   Containers keep a count only, so items below 100 durability never go in.
2. It tops up partial stacks of the same item and durability across all eligible tabs in order.
3. If any units remain, it starts a new stack on the first matching tab with room.
   It can rotate the new stack to fit. It leaves existing items in place.
4. Items the stash doesn't have yet, and what finds no room beside its kind, go to the first tab
   with room. Only what fits nowhere stays in your bag. A partial stack returned
   to the bag can move to a different slot.

For example, if a battery stack holds four, with three on tab 2 and two on tab 5,
four more batteries fill both existing stacks and start a stack of one on tab 2 if it fits.

It handles one tab or one bag stack per frame, so a full bag takes a second or two.
If you open your inventory or leave the bunker meanwhile, it stops between two stacks.

**Keep in bag.** Right-click an item and pick **Keep in bag on/off**. A yellow padlock shows in its
corner and Quick Stack leaves that stack alone until you pick it again. The mark is saved with the
stack; a stack you join it to takes it over.

## Install

1. Close the game. Back up your saves before trying the mod. The Windows save folder
   is `%LOCALAPPDATA%\ZERO_Sievert`.
2. From the game folder in Steam, open **Mods**. Extract the ZIP there so you have
   `Mods\Quick Stack\init.script`, with the icon and metadata beside it.
3. Enable **Quick Stack** in the in-game mod manager. It uses Mod API 5 directly and
   needs no loader. In co-op, install the same version on each machine.

Each player controls their own backpack and stash. The mod makes no network calls and
does not use a teammate's items or the separate Shared Stash mod. Its text
follows the game's language: Korean (also with the Vanilla Korean Translation Revision mod),
Simplified Chinese, Traditional Chinese, and English for the rest.

**Sort by type** with the game's own stash sort button. With multiple tabs unlocked,
click **Sorting: this tab** to change it to **Sorting: all tabs**, then **Sort Type**.
This may move items between tabs and change which tabs match next time you use F10.

## What stays put

- Quick slots, equipped gear, the selected ammo ID of either equipped gun, quest-flagged
  items and items requested by active quests. Tracking a craft alone does not block a transfer.
- Guns, containers in your backpack, stacks marked Keep in bag and items with another mod's data. Loose meds and
  food can move. Keep supplies you need in quick slots.
- **Protected tabs** are listed by number in the notice. The game's stash writer rebuilds
  an entire page, even for one quantity change. Quick Stack skips pages with weapons,
  food you cooked (it would lose its cooking skill bonus), nonempty
  mod data, unsupported fields, invalid stacks or unsafe layouts.
  Keep common materials on a separate tab if your gear tab is protected.
- **Tabs with a container** are not rebuilt: that writer would cut the container to one stack.
  Quick Stack changes the counts in the stash data directly, as the game's own crafting does, so
  guns and cooked food beside a container are safe. This uses game functions outside the mod API.
  If a game update hides them, tabs with a filled container are protected again.

## Recovery and compatibility

- F10 ignores raids and open inventories. Allow three complete frames after closing a screen
  for trading mods to restore the backpack. A keypress during that time is discarded.
  Avoid running another auto-deposit mod on the same key or using F10 if a trader mod
  has reported unsaved changes.
- The game saves after every stash change and keeps five automatic backups. One press can
  replace all five, so use your own copy of the save folder as the backup.
- Each backpack stack is handled separately. A rejected page write or bag removal triggers
  rollback of that stack's page changes. Earlier successful transfers remain.
  If the game reports a conflict or rollback cannot be verified, stop, check both inventories
  and restore your backup if needed. The game has no atomic multi-page transfer API.
- If the game cannot put leftover units back into your bag, the mod stores the outstanding
  amount in this save. Free space and press **F10** to retrieve it. That press only handles
  recovery. Resolve any such notice before you disable or remove the mod.
- To remove, close the game and move the **Quick Stack** folder out of **Mods**.

## Changes

**0.1.9**

- Added Traditional Chinese text.

**0.1.8**

- Added Simplified Chinese text and polished the Korean.

**0.1.7**

- An item you protected with Quality of Life and unprotected again is stored like any other.
- Korean text also shows with the Vanilla Korean Translation Revision mod.

**0.1.6**

- Items new to the stash are stored on the first tab with room.
- Keep in bag: a mark on a stack that Quick Stack leaves alone.

**0.1.5** (not published)

- Removed 0.1.4's check that refilled containers cut by other mods. It missed cases, and the fix belongs
  in the mod that does the cutting.
- Known conflict: Sell from Stash 1.0.1 saves every tab it showed with `StashSetPage`, which cuts each
  container on it to one stack. Don't open a tab with a filled container on a trade screen.

**0.1.4**

- Refilled containers cut by another mod (removed again in 0.1.5).

**0.1.3**

- Containers count as stacks, and tabs with a filled container are no longer skipped.

**0.1.2**

- The key is now F10. F7 is also the Faction Healthbars menu, F8 is a Friendly Face toggle, and F11 is the
  game's own FPS and debug overlay.

**0.1.1**

- Fixed: 0.1.0 never moved anything. The game saves item positions half a pixel off the
  grid (64.5), and 0.1.0 only accepted whole numbers.
- Fixed: items found, bought or crafted since the save was loaded stopped the whole press.
- Fixed: one item bought from a trader, or gear seen by the repair list, protected its tab.
- Fixed: a tab with food you cooked was rewritten, which cleared its cooking bonus.
- The work is spread over frames. The game ends a mod function that runs for a second.

## Verification

From this directory, run `python -B -I -m unittest discover -s tests` to execute the
shipped Catspeak script in the offline API model. `python -B -I tools/pack.py` rebuilds
the icon and the installable ZIP under `dist`. Both commands use the Python standard library.
The archive contains only the three mod files.

Targeted the installed 1.5.2 VM's inventory functions and the bundled API 5 documentation.
The offline model does not compile the mod in GameMaker, run the save system or simulate
Steam networking. For a live check on a backed-up save, try the battery example, reopen
the stash, save and reload, then verify the same totals. In co-op, check that one player's
F10 leaves the other player's bag and stash unchanged.
