# Shared Stash (Co-op) — ZERO Sievert mod

A 5-page shared stash (8 × 11 cells per page) for a co-op squad. Everyone in the session sees the
same stash, and can put items in and take them out.

**Building, crafting, selling and quests with shared items.** The game's build site, bench,
traders and quests only count what *you* carry or keep (a mod can't change that), so the mod
brings shared items to your bag for you:

- **Track it and the materials come to you.** Press **Track** on a base module (kitchen,
  scavenger, …) at its build site, on a recipe at the bench, or on a quest. Anywhere in the
  hideout, what it still lacks (beyond your bag and personal stash) comes from the shared stash
  to your bag within a second or two, also when a teammate puts it in later. Only what is missing
  comes out; the rest of a stack stays shared.
- **Selling:** take what you want to sell out of the shared stash at your stash first (the shared
  page is not shown on trader screens), sell it, and put back what you don't sell.
- **Take tracked** at your stash fills your bag up to the amounts you track, also when your
  personal stash already holds enough.
- Every item's tooltip says how many the shared stash holds ("In shared stash: 12").

Game 1.5.1, Mod API 5. Every player in the squad needs the mod, the same version.

Languages: English, Korean, Simplified Chinese and Traditional Chinese, following the game's setting
(the Vanilla Korean Translation Revision mod's Korean too). Players in one squad can use different languages.

## Install

0. **Back up your saves first.** Copy the folder `%LOCALAPPDATA%\ZERO_Sievert` somewhere safe.
   This mod writes its data into your save.
1. Copy the `mod` folder into the game's `Mods` folder and name it `Shared Stash`:
   `...\steamapps\common\ZERO Sievert\Mods\Shared Stash\` (holding `init.script`, `meta.ini`, …).
   Create `Mods` if it isn't there.
2. Start the game, open the **mod manager**, and make sure **Shared Stash (Co-op)** is enabled.
3. Everyone you play with needs it too, the same version. It is on the Steam Workshop (item
   3859330434): subscribe there, or when joining a host who runs it, press **Get the host's mods**
   on the co-op panel, then **Load mods and rejoin**. Copying the folder works as well.

To publish an update, keep the `[leave blank]` and `workshop_id` lines the game's uploader added at
the bottom of `meta.ini`: without them it uploads a new Workshop item instead.

To uninstall, delete the `Shared Stash` folder. Items still in the shared stash stay in the host's
save data, and come back if the mod is installed again.

## Use

In the hideout, open your stash and go to an **empty** stash page. A **Shared** tab sits right
under the stash's page tabs. Click it, and the shared page shows over the empty page, like a 15th
page.

**Why an empty page:** the game's inventory screen takes every click, also one on a mod's panel,
so a click on the shared page would also pick up a personal-stash item drawn under it. Over an
empty page there is nothing to pick up. If the page you are on holds anything, the tab says which
page is empty; if an item lands on the page under the shared page (a shift-click from the bag),
the shared page closes at once.

- **Put in:** drag an item from your bag onto the shared page (or onto a page button, or the
  Shared tab), or right-click an item and choose **Put in shared stash**. From a personal stash
  page, drag the item onto the **Shared** tab (the shared page can't show over a page with items).
- **Stacking:** what you put in joins the shared stash's stacks of the same item first (up to the
  host's stack limit): the stack you drop it on, then that page, then the other pages. Only the
  rest takes a new place. A stack someone is taking out is left alone, and stacks that differ in
  durability or mod data stay apart. When the stash is full, an item goes in only if stacks can
  hold all of it. Stacks that were already there before v1.4.0 stay as they are.
- **Take out:** click an item, or drag it onto your bag. It goes into your bag. A stack that doesn't fit comes out in part,
  and the rest stays in the shared stash.
- **Move:** drag an item within the page, or onto a page button 1–5.
- **Take tracked** (stash screen): brings what your tracked crafts and quests ask for, up to that
  amount in your bag. What your personal stash holds doesn't count here, scrap boxes included. A
  bigger stack comes out in part.
- **Track** on a base module, recipe or quest brings what it lacks by itself (see above). An
  item you still track that you put in the shared stash comes back to you: untrack it to share it.
- Clicking one of the game's own page tabs shows your stash again.
- Quest items can't go in.
- The shared page shows only beside your stash (not on trader screens or your bag alone).

Whose stash is it? **The host's.** The stash is kept in the host's save. In solo play you have
your own, and in a session you see the host's. A player who hosts another time brings their own.

## Limits

- **Crashes can lose or duplicate items in transit.** Each game keeps its own save, and a crash
  rolls a game back to its last save. A transfer made after that save can come back on one side
  while it also stands on the other (measured in the tests: a host that crashes after a withdrawal
  ends up with the item in its stash and in the player's bag).
- **A transfer waits for its host.** An item you put in while one player hosts is in that host's
  stash. If the session ends before the host answers, the transfer finishes the next time that
  player hosts (a dot on the Shared tab shows transfers waiting). Nothing is handed back early:
  that could duplicate it.
- **The stash belongs to whoever hosts.** Playing with a different host shows that host's stash.
- **An item someone is taking stays reserved** until that player comes back (it shows as being
  taken).
- **Stack data:** a stack that comes out in parts gives each part the same mod data (for example,
  a mod's custom name on the stack).
- **Copied saves:** two players on copies of one save are told apart by their Steam accounts;
  in LAN sessions there are none, so don't share copies of a save there.
- **LAN and Steam:** an item taken in a Steam session finishes its transfer in a Steam session;
  over LAN it stays reserved until then.
- **Bag space:** shared items come to your bag, so they need room and count toward your weight.
  What doesn't fit stays shared, and comes when you make room.
- **Quest counts:** a quest's tracked count is its whole objective, so the mod tops you up to that
  whole count (minus what you carry and keep).
- **Host migration** (only in other mods' game modes; the game's own co-op never changes host):
  tested only in the simulator. After two quick host changes back and forth, the host may see the
  middle host's stash until it loads its save again; an item it puts in meanwhile waits for that
  player to host.

## First test in the game

Earlier versions have been played in co-op. The stacking in v1.4.0 has only been tested in a simulator of
the game's mod interface. Back up your saves, then check these in order and send
`mod_logs\shared_stash_coop.log` either way.

**1. The shared page over an empty stash page (solo).**

1. Open your stash on a page that holds items and click **Shared**. Expected: it does not open, and
   a message names an empty stash page (or asks you to empty one).
2. Go to that empty page and click **Shared**: the shared page shows.
3. Put a bandage in through right-click → **Put in shared stash**, drag a bag item onto the shared
   page, and click a shared item: it goes to your bag. **Nothing of your personal stash may move or
   stick to the pointer.** If anything does, stop and report it.
4. Shift-click a bag item. It lands on the stash page under the shared page: the shared page
   closes at once and the item is visible on your stash page. Move it away and click **Shared**
   again.
5. Click one of the stash's own page tabs: your stash shows again. The stash's **Sort** button
   (top right, above the grid) stays visible over the shared page; clicking it closes the shared
   page so the sort menu shows.
6. Open a trader: no **Shared** tab and no shared page there.
7. If you had used the v1.2.0 test build: its "Old shared stash key" leaves your bag in the
   hideout (the log says "removed the old shared stash key"); one on a stash page is pointed out.
8. With the shared page open, right-click an equipped gun and a bag item near the right edge of
   the bag: if the game's menu opens hidden behind the shared page, report it.
9. The log's first line for this run says `loaded v1.4.0`; presses on the panel are logged as
   `probe: ... (stash page N)`.

**2. Solo basics.** Take an item out and sell it at a trader; track a craft and use **Take
tracked**. Quit to the menu and load the save again: everything is still there.

**3. Building with shared items** (two players, the guest builds): the host puts a base module's
materials in the shared stash; the guest presses **Track** at the build site and the materials come
to the guest's bag within about 2 seconds.

**4. Two players.** The guest's panel says "Shared stash of <host>". The guest puts an item in
and the host sees it; the host takes it out. The guest leaves and joins again: the stash is
unchanged.

## Tests

`python -B -m unittest discover -s tests` runs the mod's script in the simulator (`tools/zsmock.py`). It takes a
few minutes.

## If something goes wrong

The mod writes one line per transfer to `mod_logs\shared_stash_coop.log` in the game's save
folder (`%LOCALAPPDATA%\ZERO_Sievert`). Send that file from every player, with what you did.
