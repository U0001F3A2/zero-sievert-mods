# Shared Stash (co-op) — design

Target: ZERO Sievert 1.5.1, Mod API 5 (Catspeak). Facts below cite the official docs shipped in
`ZERO Sievert/Modding Documentation` (abbreviated `docs/`).

## What the API allows (constraints that shape the design)

| Fact | Source |
|---|---|
| Each player's inventory and save belong to their own machine; nobody else's game changes them. | docs/Co-op/Overview |
| Host is the authority; guests reach it with `CoopCallHost` (≤ 8 KB JSON, 10 s timeout → `ok == false`). | docs/Co-op/Networking |
| Shared state is host-write, session-only, ≤ 64 KB per mod. Reliable channel message ≤ 32768 bytes. | docs/Co-op/Networking |
| Solo play is a session of one: `CoopIsHost()` true, `CoopCallHost` runs the handler inline. | docs/Co-op/Overview, Networking |
| `FileData*` is per mod and stored in the player's save. | docs/Functions/File Data, Shared Hideout mod comments |
| Callbacks cannot see `let` locals; only mod variables. | docs/Programming Language (Catspeak)/Pitfalls |
| No filter or event lets a mod add a material source for crafting / base building, or a sell source for traders; nothing changes what a quest counts. The trade screen sells only from the bag and quick slots (it has no stash grid). The bench and build site count bag + personal stash (inferred, not documented: modding.ui:4 "the parts in your bag and stash", QoL's material count). | docs/Mod API 5/Player and Items (filter list), docs/Co-op/Filters, LootTake, ZS_vanilla/ui/inventory_trader.ui |
| `LootTake` removes an item shown on the inventory screen (bag, quick slots, gear, open stash page or container; on the trade screen only bag/quick slots). `InventoryAdd` adds to the bag, open or closed. | docs/Functions/Items/LootTake, Inventory/InventoryAdd |
| `item_dropped_on_mod_ui` + `MouseOverModUi` let a mod panel receive drops. | docs/Mod API 5/Player and Items |
| The stash locker object is not exposed to mods (no world coordinates). | exposed_values.txt, Pre-Existing Objects |
| Quality of Life (installed) already replaces `inventory_stash.ui` / `inventory_trader.ui`. | QoL init.script `lfs_live_files` |

## Decisions

1. **The shared stash is the host's.** It is a ledger stored in the host's save (`FileData`).
   Whoever hosts provides the stash; in solo play you use your own (you are your own host).
   No durable guest copies → no two saves can both hold the items (no forks, no dupes).
2. **Item-level, idempotent operations** (`put`, `take`, `move`), each with a client-made `op` id.
   The host records each op's result until the client acknowledges it, so a retried op
   (timeout, reconnect) returns the original result instead of applying twice.
3. **Remove first, journal locally.** A deposit takes the item off the screen first, journals it
   in the client's own `FileData`, then calls the host. A withdrawal is journalled before the call.
   Unresolved journal entries are retried with the same op id whenever that host is reachable.
4. **UI = a mod-drawn panel** on the stash screen (and on the trader screen; superseded in v1.3), toggled by a
   "Shared stash" button placed right below the personal stash grid. Drop an item on the panel to
   deposit; click an item in the panel to withdraw it to the bag. 5 pages × 8×11 cells.
5. **Selling / building**: vanilla consumes only what the player carries or keeps, so the mod
   brings shared items to the bag (see "Using shared items" below). Shared items are not counted
   by the crafting/build screens until they arrive.
6. **Sync**: shared state carries only small per-page revision numbers; page contents travel on a
   reliable channel in chunks sized by measured JSON length.

## Revised after research

- **No channels.** Page contents fit in shared state (≤ 88 entries/page × ~40 chars as compact
  arrays → ≤ ~18 KB for 5 pages, under 64 KB). The host publishes `meta` + `p0..p4`; every machine
  (host and solo included) renders from `CoopStateGet`. All mutations go through one
  `CoopHandleCall("op")` handler. (Decision 6 superseded.)
- **Placement** ("right below the personal stash"): a 15th tab-style button "Shared" at
  [1752,932,1816,984], directly under the stash's 14 page tabs. When on, the shared page is drawn
  where the stash grid is (anchored to `stash_page_draw`'s live rect, default [1208,224,1720,928]),
  64-px cells, so it reads as "another stash page". Same placement on the trader / plain inventory
  screen (over the trader shelf). (An alternative layout over the gear column was removed after
  review: its button sat on the vanilla sort button, and the vanilla screens have no free area
  large enough for an 8×11 grid. Whether clicks on the panel also reach the hidden vanilla grid
  is undocumented: it is the first in-game check in the README.)
- **Vanilla pop-ups**: `draw_gui` draws over the game's menus, so the panel steps aside while the
  pointer is on one of the game's items whose tooltip could reach it (`inventory_item_hover`;
  tooltips are ≤ 700 px wide, right of their item), and closes on a left or right click on the
  vanilla page tabs (a right click opens the tab's icon picker beside it).
- **Deposit**: drop an item on the shared page, or right-click → "Put in shared stash" (works on
  personal-stash items too, since `LootTake` accepts an open stash page). Validation happens before
  `LootTake`: hub, quest item, `ItemExists`, size, JSON ≤ 2500 chars (see Protocol).
- **Withdraw**: click a shared item → host reserves it → client `InventoryAdd`s in chunks of
  `ItemGetStackLimit` (read now) → client reports how many were added → host removes or reduces it.
  Drag inside the panel moves an item (own drag, not the game's); let go on the bag's grid
  (132..644, 224..928 in `inventory_exec_shared.ui`) it is taken out as by a click.
- **Items are kept unturned** on shared pages (rotation 0) — avoids the undocumented sprite
  origin / rotation domain; the full loot struct (all keys but `placement`) is stored untouched.

## Protocol (v2 — after Codex review)

Ids: `lid` = ledger id (random, made once by the ledger owner); `cid` = client id (random, made
once per save); `o` = op id (random, made when the op is created, never changed).

Shared state (host writes): `meta = {v, lid, b, hk}` — `b` = a random id made for every full
publish (a guest tells its own game's leftover state from the host's even when both saves have
the same `lid`, e.g. a copied save); `hk` = the host's hashed Steam ID, or 12 dashes when unknown.
After a host change, a guest uses no stash until the new host names its own: it calls `who`
(answered only by the current host, changes nothing) and shows a `meta` only when its `b` is the
one in that answer — whether the new host's `meta` arrives before or after the guest hears of the
change (the docs don't order them). An answer from before a later host change is not used. A
shared-item press or button press made on one stash does nothing on another; a game drag keeps
the stash shown when its button went down, and a drop on another stash is refused. Where the
press began still counts across the change: an item the game picks up from under the panel is
never put in. `meta` is always the same size (fixed-length ids, no host name: each game reads it with
`CoopGetPlayerName` of the first slot of `CoopGetSuccession()`), so pages that fit beside it
always fit again. `pN = [[u, item, q, d, x, y, w, h, "h" | "-"], ...]` ("h" = being taken; the
same width either way, so a withdrawal never makes a page bigger than it was accepted).

A `put` or `move` is accepted only after its page was shared (`CoopStateSet` true); otherwise it
is undone and refused (`full` / `noroom`), so no entry exists that the squad cannot see. A full
publish (save loaded, session start, host change) removes `meta` first and sets it last, only
when every page was shared, so no one reads one stash's pages under another's `meta`; what fails
is retried by the timer. A host in the menu (no save loaded) removes `meta` and the pages when a
session starts.

Call `op` args `{lid, cid, o, k, ...}`; result `{ok, o, ...}` or `{ok:false, o, why, retry|fatal}`.

| k | args | effect on host |
|---|---|---|
| `sync` | pend [tokens], rcpt [{t,u,q}] | for each entry held by cid: token in `pend` → keep; token in `rcpt` → settle with that q; else release. Sent first on every new contact with a host. `pend` lists every `take`/`done` of this `lid` in the journal, whatever host account it waits for (its item stays held; sending stays bound to the account). |
| `put` | page, x, y, loot | (v1.4.0) first tops up stacks of the same item, then places the rest at (x,y) if free, else first free on page, else any page; fatal `full` (nothing changed). See **Stacking deposits**. Answer `{u, page, x, y, n}`: `n` units joined stacks; `u` the new entry, or the first stack joined when nothing was left. |
| `take` | u | hold entry with token `o`, return its loot; fatal `gone` / `busy`. A tracked withdrawal's record also carries `n`, `it`, `tk` (kept by the client, never sent): the client adds at most `n` and reports it in `done`, so the host settles a part like any partial withdrawal. |
| `done` | u, t, q | entry must be held with token `t`: q ≥ qty → delete, else qty −= q and release |
| `move` | u, page, x, y | move if it fits (ignoring itself) |
| `who` | — | none: returns `{ok, lid, b}` of the stash this host shares (asked after a host change) |

Every answer carries `hk`, the host's own hashed account ("" when unknown). A granted `take`'s
journal record takes that `hk`, so its `done` goes only to the host account that holds the item
for this player (a `take` asked over LAN and granted over Steam is settled over Steam). A `done`
whose caller's account is unknown for an item held for a known account gets `retry` (not kept as
a receipt): the client keeps it instead of dropping it, so a later `sync` cannot release an item
the player already has.

Host receipts `cl[cid] = {at, r: [{o, g, r, s, h, a}]}` (`at` = a ledger counter, `s` = the
caller's hashed account, `h` = the host's, "" when unknown). A player sends one op at a time to a
host account from one account of its own, so a new op from the same `cid`, `s` and `h` means the
earlier answers to that stream arrived (`a` = true); the same save run by another host account
(a copy) is another stream. Only answers that arrived are dropped: beyond the newest 64 per player, and all of
them for players beyond the 16 that used the stash most recently. Answers not known to have
arrived are kept (at most one per player id, caller account and host account). `g` is the op's signature: a known `o` with the
same `g` replays `r`, except `take`: its loot is returned only while the entry is still held with
token `o` (else fatal `gone`), so a settled withdrawal can never be paid twice. An unknown `o` is
applied. Validation happens before any mutation; the mutation and its receipt are written
together, then saved, then published. A `cl` entry is made only when a receipt is added.

Holds also record `hs` = the first 12 hex digits of `StringSha1("shared_stash_coop:" + Steam ID)`
of the player who took it (from the slot the host stamps on the call). `sync`, `done` and a `take`
replay leave a hold with a known `hs` alone unless the caller's is the same (an unknown caller —
solo play, LAN — counts as different): a second player on a copy of someone's save (same `cid`)
cannot release or settle that player's hold. Such a
refusal is not kept as a receipt: the copy shares the player id and the op ids, so it would
otherwise become the answer to the owner's own retry.

Client journal (FileData `journal`, written in the same step as every bag change):
`{o, lid, hk, k, a, st}` (`hk` = the host's account from `meta` when the record was made: a record
goes only to a stash with the same `lid` and, when `hk` is known, the same host account — a copy of
the host's save has the same `lid`); `st` = `send` | `ret` (give back to bag; remaining quantity persisted after
each partial add; done in the hub whoever hosts). One call in flight; per-host FIFO (records
for another host wait, others proceed); at most 64 records per host's stash and 256 in all. A
guest sends at most 10 calls per half second (the host answers ≤ 30 calls/s per guest). Transport
failure (`ok == false`) → resend the same `o` with backoff. A call the game refuses to send
(`CoopCallHost` false: too big) never reached the host: a `put` gives the item back, a `take` or
`move` is dropped, a `done` keeps trying. `put` fatal → `ret`. `take` ok → add in stack-limit chunks → the same record becomes
`done {u, t:o, q:added}` with a new `o`, in the same step. Settled `done`s leave a receipt
`{t,u,q,lid}` (last 32) for `sync`.
Size: loot JSON ≤ 2500 characters (8 KB call cap, worst case 3 bytes/char).
Measured in the simulator: a full stash's shared state, every entry held and the longest ids,
49,842 of 65,536 bytes (`test_full_stash_state_fits_in_64kb_worst_case`); the host's ledger with a
full stash (440 entries) 80,149 bytes, and 225,201 bytes once 21 players have 64 receipts each
(measured, not a bound: answers not known to have arrived are never dropped, so the ledger has no
hard cap). The docs give no size limit for FileData.

## Using shared items (v1.1)

No API makes the shared stash a material, sell or quest source, so items come to the bag:

- **Shortfall takes.** `SsTakeFor(item, want, lid, kind)` spreads a want over the item's unheld
  stacks, the last one in part. Every record it makes carries `n` (how many), `it` (the item) and
  `tk` (the tracked kind). `SsPendingTakeQty` counts `n` for takes not answered yet, so a second
  press or tick asks nothing twice.
- **Checked again on delivery.** An answer can come late: after another host's stash met the
  need, or after this host rolled back to a save where the entry id holds something else. So
  `SsDeliver` adds nothing when the loot is not `it`, and otherwise at most
  `min(n, tracked need − bag − personal stash)` read at that moment; `done` reports what was added.
- **Take tracked** (stash screen): per item, tracked need (crafts + quests) − bag − pending. Not
  − personal stash (v1.3.5): what is short comes by itself, so the button had nothing left to do,
  and said so about items the game marks as tracked. The game's counts include what filled
  containers hold (`stash_get_total_of_item`), so one scrap box can cover every need. Its records
  carry `b : true`: the checks before sending and on delivery count the bag alone too (`SsHeldFor`).
- **Tracked needs are kept supplied** (`SsAutoSupply`, every second, hideout only, on the
  tracking player's game, any screen). For each item in the shared view with a tracked need of
  any kind (build-site Track, bench recipe, quest; kinds the docs don't list too), it takes need −
  held − `SsOutQty` (the player's deposits to this stash not answered yet, and refused ones on
  their way back from any stash), rounded down, when the bag has room. It looks every second
  whatever changed, so a change between two looks or a lost race is caught by the next look.
  Guards:
  - while a transfer of one of the item's stacks waits on this stash, the item waits (what is on
    its way is not in the counts yet);
  - one item per look (two items' `InventoryHasSpace` would count the same free cells), at most
    8 transfers per look; all of the item when `InventoryHasSpace(item, need)`, else one stack;
    the next look starts after the item served last, so an item needed again and again (put back
    each time) does not starve the others;
  - just before a tracked withdrawal is first sent (`SsStillWanted`; one call is out at a time, so
    the earlier ones were delivered by then), the need and the bag are checked again: no longer
    short, or no room, drops it and the item's other unsent ones (no room: the item waits 10 s);
  - held = bag + personal stash, but for 2–2.5 s after the mod added some (delivery or refund)
    at least what it added (`SsHaveOf`): the docs don't say whether counts catch up with
    `InventoryAdd` at once;
  - after a delivery the item waits 2–2.5 s; after a bag refusal 10.5 s, and the item's other
    withdrawals not sent yet are dropped (`InventoryHasSpace` can say yes where `InventoryAdd`
    says no);
  - a tracked withdrawal never sent (no `x` in its record: `SsSend` marks it, and saves, before
    the call) is dropped when it is for another stash, or when its need is met: the host never
    saw it, so nothing is held. Without this, leaving hosts right after a look filled the journal.
    A journal read from the save drops its unmarked tracked withdrawals before the first sync: a
    crash can bring back a save older than the send, and the sync then lets the host's hold go;
  - these guards are about the player's bag: kept across co-op sessions of one save, cleared on
    entering the hideout and on another save;
  - waiting transfers are indexed once per look. (Counting the host's and solo player's inline
    calls toward the guests' 10 sends per half second was tried and dropped: it queued their
    deposits, and a quick series of them ran into the 64 waiting transfers.)
  History: the first draft (craft kind only, only when a need rose with the item already shared)
  missed the user's in-game case: Track on the Scavenger module first, bread put in afterwards.
  The second (act only when a recorded look changed) missed changes between looks (Codex).
  An item the player still tracks that they put in comes back to them. Quest `need` is the
  objective's total (ItemGetTracked docs), so the player is topped up to it. Each automatic take
  logs the need and the tracking kinds, for the in-game check.
- **Take page** (non-stash screens: trader, bag): every unheld entry of the shown page, as far
  as the 64 waiting transfers allow; the message says how many a second press will take. No
  automatic "return unsold": tagging withdrawn stacks with `LootSetData` is unsafe because a
  tagged stack merging into an untagged one passes its tag on (LootSetData docs), so the player's
  own units would be deposited.
- **Tooltip:** the `item_tooltip_lines` filter adds "In shared stash: N" from the view (QoL's
  replacement tooltip still calls `TooltipModLines`).

## Known limits (stated, not solved)

- FileData lives in the save; when it reaches disk is undocumented. Each machine's FileData + bag
  + stash roll back together to its last save after a crash. Host and guest saves are independent,
  so after a crash every transfer since the crashed side's last save can be lost or duplicated.
  No protocol can prevent that with these durability guarantees; the design chooses "never pay a
  withdrawal twice" over "never lose" where it has to choose.
- Crafting / building / selling read only the bag (+ personal stash for crafting / building):
  shared items are brought to the bag first (bag space and weight apply). Unverified in the game:
  that a build site's Track shows in `ItemGetTracked`, and whether its have / need display
  refreshes while open.
- A pending op for host H waits until H hosts again (no reclaim: reclaiming could duplicate).
- An item reserved by a player who never returns stays reserved.
- The stash belongs to whoever hosts; playing with a different host shows that host's stash.
- Splitting a stack on withdrawal copies the stack's `LootSetData` data to every part.
- Copied saves: telling copies apart needs Steam IDs (none in LAN sessions). A withdrawal settled
  for one host account stays reserved in a copy of that host's save run by another account.
- A withdrawal granted over Steam settles only over Steam; over LAN its item stays reserved.
  With a host whose account is unknown and a player whose account is known (not seen in normal
  setups), a settlement waits at the head of that player's queue until both are on Steam.
- Host migration exists only in other mods' game modes (`Mod API 5/Host Migration.txt`: the
  built-in `zs:coop` never migrates; migration is Steam only). Tested in the simulator under both
  orders of `coop_host_changed` and the new host's state. Not handled: a shared-state write from a
  host that has already handed the session on, applied after the session came back (two quick
  changes, A → B → A). In the simulator, with such writes applied, host A then shows B's stash
  while the guests show A's; a deposit A makes meanwhile waits in A's journal for B (nothing is
  lost), the guests' transfers work, and A's view is right again once A loads its save. The docs
  don't say whether the game applies such a write.
- The fuzzers (`tools/fuzz/`: `python tools/fuzz/fuzz_conservation.py <first seed> <count>`, likewise
  `fuzz_hosts.py`; `fuzz_ui2.py <from> <to>`; `fuzz_events.py`, `fuzz_host.py`) cover network faults, session ends and saves; they do not switch LAN/Steam, migrate
  hosts or copy saves (those are covered by the scenario tests only).


## Presses on the panel and the game's grid under it (v1.1.1)

The panel is drawn over the stash grid (or a trader's stock), and the game still handles presses
on its own grid there: `MouseOverModUi` only stops gunfire and makes a drop target, and no API
cancels a drag or blocks the grid (the `item_dropped_on_mod_ui` docs advise drawing away from the
game's grids; no free 512 x 704 area exists on the 1920 x 1080 inventory screen). In-game report
(2026-12-20): clicking the shared page also picked up and dragged the stash items under it.

- While the pointer is on the open panel or the tab, and the game drags nothing, the mod holds the
  player's input (`PlayerSetInputLocked`, asked again every frame, let go on every way out). The
  docs don't say whether the inventory screen obeys it; other mods use it "to keep clicks from
  leaking below as much as possible". Not verified in the game yet.
- A drag the game still begins under the panel: until it ends, `MouseOverModUi(true)` every frame,
  so wherever it is let go the game puts the item back (documented), and the drop is not taken as
  a deposit. Shift-click and right-click on the hidden item are not covered if the hold doesn't work.
- `SS_PROBE` logs each press on the panel, whether input was held, and any drag the game began
  there (`probe:` lines).

## The shared page only over an empty stash page (v1.3)

The in-game log of v1.1.1 settled it: a press on the panel also reaches the game's stash grid under
it, and the game picks up the item there (PlayerSetInputLocked and MouseOverModUi don't stop it;
the docs of item_dropped_on_mod_ui say to "draw your drop area away from the game's own grids").
v1.2's own container screen (ContainerOpen on a key item) was dropped after testing.

- The panel is shown only on the stash screen (StashIsOpen), never on a trader's screen or the bag
  alone, and only while the stash page the screen shows is empty: `stash_page_draw` names the
  page, `StashGetPage(page)` gives what is on screen now. Over an empty page a press finds nothing
  of the game's to pick up.
- The Shared tab opens the panel only over an empty page; otherwise it names the first empty stash
  page. The panel closes on the first frame an item is on the page under it (a shift-click from
  the bag lands there) or the game reports the pointer over a stash item (inventory_item_hover
  "stash"). While no page was drawn in the last 3 frames, the panel is neither drawn nor pressed,
  but stays chosen.
- The input hold of v1.1.1 is gone (it did not stop the grid). The guard for a drag the game
  begins under the panel stays as a second line of defence.
- "Take page" was a trader-screen button: gone with the trader panel.
- v1.2.0's "shared stash key" item stays registered so a save that holds one loads; it is removed
  from the bag once per hideout visit while the inventory screen is closed (InventoryRemove).
- After Codex's review: a panel that was not shown in the last frame takes no press, release or
  drop (`ss_shown_open`); a press made before the page went unknown is dropped; any drag the game
  begins cancels the mod's own press, and one begun on the panel closes it (the page was not empty
  after all). The stash's own Sort button (`inventory_stash.ui`: 1680,160 to 1720,200, the only
  game control under the panel besides the grid) is left uncovered; a press on it closes the panel
  so its menu shows. The old key can't be put in.
- Not handled: a save holding a v1.2.0 shared page still open or being written back (lease, staged
  page or commit). Under v1.3 such a page's take would be forgotten (Codex, v1.3 review #1). v1.2.0
  was a local test build only, so nothing needs migrating.
- The stash screen's layout is in the game's `VM/ZS_vanilla/ui/inventory_stash.ui`: the grid, the
  stash's name (text), the 14 page tabs (1752..1816, from y 148 every 56), Store All (below the
  grid, left; Enter too: it fills the shown page, which closes the panel) and the two Sort buttons.
  The Shared tab (1752..1816 x 932..984) sits just below the last page tab (876..928), over
  nothing of the game's.
- After the independent review (workflow, 6 agents): no margin below the grid (Store All sits just
  under it); an old key on a stash page is pointed out once per hideout visit (pages are only
  rewritten whole, so it is not removed); the trader-screen refusal says the trader wording again
  (StashIsOpen, not the stash-screen flag); the load line names the version (`loaded v1.3.1`).
  Not changed: a game pop-up (a context menu) that opens under the panel; to be checked in game.
- After Codex's follow-up review: a press on a header button (page, Take tracked) also dies when
  the page goes unknown; the corner left open around Sort (to the panel's right edge, down to 4 px
  under the button) is neither drawn nor claimed (`SsOnPanel`, one rectangle for both); a panel
  stepped aside for a tooltip counts as not shown, so a press on the first frame back is not ours;
  the old-key hint goes straight to the notices.

## Stacking deposits (v1.4.0)

Asked for in play: every deposit made a new entry, so the stash filled with many small stacks of
one item (28 entries of scrap_food in one case). The host's `put` now tops up stacks of
the same item first, as the game's Store All and shift-click do (`FindEmptyPlace` with merging on:
same item, quantity under `item_get_stack_max`; the stack joined keeps its own fields).

- **Where:** only in the host's `SsOpPut`, so it works whatever version the guests run (a v1.3.1
  guest's deposits join too; its log names the stack). A v1.3.1 host does not stack.
- **Order:** the stack under the drop cell (a drop on a stack, as in the game), then the put's page,
  then the other pages, each in ledger order.
- **Which stacks:** same item; not held (a stack being taken is settled by what it holds: a merge
  into it would go to the taker, and merging one away would make its `done` "gone" and duplicate);
  quantity a number below the host's `ItemGetStackLimit` (limit 1 never joins; a stack above a
  lowered limit is not grown); alike in every key but `quantity, x, y, rotation, seen,
  created_from_player, placement, page, min_level` (where an item lies or whether it was looked at),
  compared as JSON. So durability, `mod_data` and any field this mod can't name must match: stricter
  than the game (which lets the stack joined keep its own data), so a unit never changes by joining;
  vanilla stackables are all at durability 100. A same-item stack kept apart is logged on the host.
  A stack whose grown loot would pass `SS_LOOT_MAX` is not grown (it could no longer be taken).
- **All or nothing:** the plan (stacks to top up, the remainder's place) is made before anything
  changes. If the remainder has no place the put is refused `full` with nothing changed: the
  depositor's record holds the whole item and gets it all back, so a part kept would be duplicated.
  Every page touched must be shared (`CoopStateSet`); if one can't be, every quantity goes back,
  the new entry goes, dirty flags are restored and the pages already shared go out again.
- **Ids and receipts:** `next` moves only when an entry is made. A replayed `put` (same `o`, same
  signature) is answered from its receipt as before, so a lost reply never adds twice.
- **Client:** the deposit's early "full" check also passes when a shown stack could take the item
  (same item and durability, not being taken, under the local limit); the host decides. The drag
  ghost shows a fit over such a stack.
- **Not done:** stacks already in the stash stay as they are (joining existing entries would
  delete entries others may be taking or moving); a drag of a shared stack onto another does not
  join them.
- Tests: `tests/test_stack.py` (incl. share failure on either page, lost reply, held stack,
  full stash, v1.3.1 host/guest). The conservation fuzzers give stackables durability 100 three
  times in four so deposits join, and print the number of joins.

## Languages (v1.4.0, v1.3.4; Traditional Chinese v1.3.6)

- English, Korean (`korean`, and `corean` of the Vanilla Korean Translation Revision mod) and
  Simplified and Traditional Chinese (`chinese_simplified`, `chinese_traditional`); any other language
  gets English. `SsT(en, ko, zh, zht)` picks the text when it is shown, on the machine that shows it. Shared state, journals and answers carry codes only.
- `SsSay(en, ko, zh, zht)` logs the English text and shows the player's.
- The menu entry's name is its label. English keeps the descriptor `shared_stash_coop.put`
  (lang/english.csv); Korean and Chinese are plain-text names, because rows for a language another mod
  adds may not stick. `item_action` takes all four.
- `language_changed` renames the menu entry (only if it is in the menu) and the old key, and drops the
  message on the panel. `enter_hub` sets both again, for a language added after this mod was loaded.
- BoldPixels has only Latin letters: Korean and Chinese labels are measured and drawn in the game's font.
- Traditional Chinese takes the game's own words (its chinese_traditional.csv): 儲藏 (stash), 儲藏頁面
  (stash page), 掩體 (hideout), 追蹤 (track), 快速欄位 (quick slot), 耐久度, 主機, 背包. It is not the
  Simplified text converted.
- Tests: `tests/test_lang.py` (`SS_MOD_DIR=build/v1.3.6` for the live line; of the whole suite only
  `test_stack.py` fails there, as builds before v1.4.0 don't stack).
