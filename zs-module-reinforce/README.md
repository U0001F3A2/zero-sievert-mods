# Module Reinforcement (ZERO Sievert 1.5.1, Mod API 5)

Base modules no longer stop at their last level. On the build screen, a module at its top level
shows its next reinforcement (+1, +2, +3 and on, with no top level) the way the game shows a level:
**Now** and **Next level**, the materials with how many you have and need, and an **Upgrade** button.

- **Diminishing returns.** Each reinforcement continues the module's last vanilla step at 75% of the
  step before it. All reinforcements together add at most three more vanilla steps.
- **Cost.** The module's last vanilla upgrade materials × 1.5ⁿ for +n (×1.5, ×2.25, ×3.4, …),
  rounded up. They come from bag and stash the way crafting takes them: equipped gear and quick
  slots are never used. The level is granted only after everything has been paid.
- **Other mods' storage cases.** Materials the game counts but its bag-and-stash call cannot take
  (ZS+ storage cases) are asked for through the call the game's crafting pays with. If they still
  do not come out, nothing is bought and what was taken is given back. Not tested against ZS+ itself.
- **Buying.** Open the module's slot as for any upgrade. The card shows what the next
  reinforcement changes and each material as have / need (red when short, with the game's "Short:"
  line). Click **Upgrade (Lv 4 +3)** or press Enter (or Space: the game reads both as Enter there).
  Clicking while short of something, the toast says what; Enter then does nothing, as the game's
  own Upgrade. Enter works while nothing on the screen has the keyboard focus, as when it opens.
  After the arrow keys moved the focus to Back or Uninstall, Enter is theirs: click Upgrade, or
  reopen the slot.
- **Track.** The **Track** toggle left of Upgrade marks the next reinforcement's materials the way
  the game's Track marks an upgrade's: the game's tracked mark on matching items in loot, the bag and
  the stash, and "Needed N to craft: <the module's top kit>" in the item tooltip, with the
  reinforcement's own amounts. It stays on after each purchase and moves on to the next
  reinforcement, as the game's Track moves on to the next level. It is kept per save and works in
  raids. Turn it off the same way. Quality of Life's material counter adds these amounts too.
  Click it, press the pad's A on it, or press Enter (or Space) with the pointer on it, as the game's
  own Track. The arrow keys do not reach it: the game's focus list has only its own buttons.
  The marks show only while the card can offer the toggle, so they can be turned off where they were
  turned on: without it (the [F] fallback, purchases off after a payment problem, a module below its
  top level), a tracked module marks nothing. An uninstalled module keeps its marks, as the game's
  Track does; install it again to turn Track off.
- **Fallback.** If the build screen cannot be used (another game version, or another mod already
  replaces the same screen file), each slot gets an **[F] Reinforce** row instead: press once to see
  the cost, again within 10 s to buy.
- **Languages.** The text is in Korean, Simplified or Traditional Chinese, or English, following the game's language setting
  (also with the Korean of the Vanilla Korean Translation Revision mod). The log stays English.

| Module | Vanilla max | Each + adds | Limit |
|---|---|---|---|
| Medical | +15 HP, bleed ×0.6, ~8 HP/min, 0.3 rad/min | ¾ of the last step | +30 HP, ×0.38, ~17 HP/min, 0.6 rad/min |
| Bed | rest/wounds ×2, HP/rad recovery ×3 | | ×3.5, ×7.5 |
| Kitchen | drains ×0.7, good status ×2, bad ×0.5 | | ×0.39, ×3.5, ×0.15 |
| Recycling | scrap ×1.4 | | ×2.15 |
| Gym | stamina +20, carry +6 kg, fatigue ×0.5 | | +50, +15 kg, ×0.12 |
| Shooting range | kill XP ×1.2, damage ×1.1 | | ×1.5, ×1.25 |
| Forge / Ammo / Garden | daily rolls 40 / 15 / 12 | | 70 / 30 / 30 |
| Workshop | repair cost ×0.75 | | ×0.32 |
| Scavenger | crate already full | rarity chances ×1.19 at +1 | ×1.75 |
| Storage | 12 stash pages | +1 page | the game's 14 pages |

Shrinking multipliers (bleed, drains, fatigue, repair cost) fall geometrically, so they never reach 0.

## How it works

A module's own level never goes past the vanilla maximum, so the build screen, furniture and saves
stay vanilla. The reinforcement ("+N") is kept in this mod's per-save data (FileData `plus_<module>`).

1. Every Begin Step, `obj_controller` runs `lista_skill_factor`, which resets `global.sk_k[]` and
   applies each installed module's bonus for its exact level.
2. This mod then moves each bonus from its top vanilla value to the reinforced value. It does this
   from two Begin Step hooks:
   - `obj_player`'s. In the hideout this runs after the controller, which is placed in the room.
   - a small mod object's. It is spawned once the controller exists and is kept at the player,
     because raids switch off instances far from the player. In raids the player is created before
     the controller, so this hook is the one that counts there.

   Both write the same values, so running twice does no harm. The player stats, sleep, crates,
   bullets, scrapping and repairs read these values later in the frame.
3. A check later in the same frame, in every room, confirms the values held.
4. Kitchen also scales the status effects, which the controller applies right after
   `lista_skill_factor`. The mod adds the same difference for the player's current states.
5. Carry weight needs one more step. `sk_k[1]` holds the reinforced value like the rest, and the
   Jogger perk and the inventory screen read it from there. But every 30 frames the controller turns
   the vanilla `sk_k[1]` into the player's carry limit inside its own Begin Step. So after writing,
   the mod sets the limit again with the game's own formula:
   `max(inventory_calculate_max_weight(backpack) + carry_weight modifiers, 0)`.

The bonus table in `mod/init.script` is generated from the game's own numbers. The first step needs a
disassembly of `lista_skill_factor`, which is not included, and a `tests/data` folder:

```
python -I tools/extract_lsf.py lista_skill_factor.dis     # -> tests/data/*.json
python -I tools/gen_table.py                               # -> the @@TABLE block in init.script
python -I tools/gen_table.py --check                       # exit 1 if they differ
```

## The build screen

The game builds a built slot's body from `ZS_vanilla/ui/base_site_built.ui`. While the mod runs, that
file's entry in the UI's file table points at this mod's `ui/mr_site_built.ui` (Quality of Life
replaces screens the same way), and it goes back when the mod stops or unloads. The mod's file builds
what the game's does. Two things are added for a module at its top level:

- The card draws the mod's layout. This is the game's own `base_card_layout` for that module,
  changed into what the game shows below the top level: Now and Next level panels, the materials,
  and the "Short:" line. The game's `base_card_draw` draws it.
- An Upgrade button sits where the game's own would be. The game hides its own at the top level.

The mod and the screen share the UI's `data` struct: plain values, and the game's own
`ux_toggle_draw` for the Track toggle (see [Track](#track)). The mod writes the cards
and a heartbeat. A click writes the card's revision, and the mod checks and pays in its own step.
A card keeps its revision while nothing on it shows changes, so a click is not lost to a refresh.
A click or Enter buys only the card drawn on screen, and a click only when the button showed the
same card when pressed as when released: a press, then Enter buying, then the release buys nothing
more. A click and Enter in the same frame buy once. A click buys only an offer the card showed as
payable: if the materials came in after the card was drawn, the card is shown again first. With the
pointer on Track, Enter turns Track instead (the screen publishes `mr_track_hover`). Enter is decided
at the next step: the screen's step, where the pointer moves and the game's own Enter acts, runs
after the mod's Begin Step, so only then is the pointer of Enter's own frame known. If the pointer
was on Track when Enter came and is off it then (it left, or the toggle went), Enter does nothing:
a purchase cannot be undone. A click released
in Enter's frame is the click's alone; Enter after the arrow keys moved the focus in that frame, or
while a popup (the uninstall confirm) is over the screen, does nothing. The screen falls back to the game's card and drops the button in these cases:

- the mod stops writing
- the module is not at its top level
- the card is not laid out for the width the screen draws it at (it is laid out again at once)

A click does nothing while a popup is open or after the slot changed. The card and button can stay
visible behind the uninstall popup.

The vanilla files' MD5s are checked first: `base_site_built.ui` and `base_card.ui`, whose card the
mod's file draws as the game's does. Any other version, another mod's file already in place, or the
mod's own file missing, and the screen is left alone: the [F] rows come back. They also come back if
another mod replaces the whole build screen with an older one (`base_site.ui` without the kit).

## Track

The game keeps tracked kits in its save (`db_read_ext("general", "tracking", "items")`) and builds
`global.item_tracking_dict` from them: a material
id maps to entries `{track_type: "tracking type craft", item_get: kit, item_req: material,
item_req_n: count}` (`item_tracking_material_reset`). Every reset (loading, quests, the bench's or the
build screen's Track, and every room entered: `obj_controller` is made in each room and its Create
loads the quests) makes a new struct. Its readers are `item_is_tracked` (the key exists: the marks),
the tooltip's tracked lines ("Needed N to craft: <name>", at most six, or five and "... +n"), and Mod
API `ItemGetTracked`.

A reinforcement has no kit of its own and costs more than the top kit's recipe. The game also drops a
tracked kit whose level is built at every load (`base_tracking_prune`). So the mod keeps its own flag
per module (FileData `track_<module>`) and adds one entry per material, with the reinforcement's
amount and the top kit as `item_get`, to whatever dict the game holds. It checks each Begin Step, in
every room, and adds them again after a reset. Its entries go into new arrays next to the game's own.
Taking them out (Track off, a purchase, the mod stopping or unloading) leaves the game's entries, and
removes a key only they held. Each entry is on record before it goes in, and the record is kept
until the last one is out, so an error halfway leaves nothing the next try would miss. Turning Track
on or off does not change the card's revision, so an Upgrade click is never lost to it.

The toggle is the game's own `ux_toggle_draw`, which the mod hands to the screen in `data`. It sits
where the game puts its Track while Upgrade shows: `r` = Upgrade's left − 40, at
`[r − ux_toggle_width("Track") − 8, 904, r, 960]`. Without those two functions (or the two width
functions Upgrade's box needs) there is no Track toggle, and nothing is marked.

Known limits:
- Stash pages granted outside the mod (the game's own storage kit) leave Storage's marks up to 15
  steps (a quarter second) before they go.
- If taking the marks out fails too (a second error right after the first, or an error while the
  mods unload), the entries left stay until the game next builds the dict again: the next room, or
  any change to the game's own tracking.
- An error in Track's part of laying out the card switches the card off, as any card error does
  (the [F] rows come back); Track's own step and the toggle's clicks switch off only Track.

## Safety

- **Track errors.** If the Track code stops with an error (its own step, reading the save's Track
  flags, or a click on the toggle), Track is switched off for the session: its marks are taken away,
  the toggle goes, and an Enter on its way does nothing. The card, Upgrade, bonuses and purchases go
  on. The save's Track flags are read in Track's own step, after the room's setup, so a failure there
  cannot stop the reinforcement levels loading.
- **Self-checks.** The mod switches itself off for the session if the written values are gone
  before the game reads them for 10 frames in a row, if a game function or array is missing, or if
  its per-frame code stops with an error. After that the game is plain vanilla: every module keeps
  its vanilla maximum. The log is `mod_logs/module_reinforcement.log`.
- **Payments.** If the game does not hand over the materials as counted, nothing is granted and what
  was taken goes back into the bag; the toast says which material to move to the bag or stash. What
  does not fit in the bag lands in a box at the player's feet, which the game deletes in the next room:
  the toast says to pick it up first. Purchases are then off until the next room or load. Materials
  not all loose in bag and stash are paid first, so a failure leaves little to give back. Bonuses keep working.
- **Removing the mod** leaves every module at its vanilla maximum. Stash pages already bought stay,
  because they are the game's own.
- **Game updates.** A module whose vanilla maximum changes is left alone until the table is
  regenerated.

## Tests

`tests/data/` is read out of the game's own code, so it is not in the public repository. Without it the
tests and `tools/gen_table.py` stop with a missing file error. Neither is needed to use the mod.

`python -I tests/test_reinforce.py` runs the real `init.script` in `tools/catspeak.py` against
`tools/zslv.py`, a model of the game code above. The model includes the build screen: a copy of
the handlers in `ui/mr_site_built.ui`, and a card draw that checks every field the game's
`base_card_draw` reads, in the shapes the game's functions give. Input lands in the game's Step
after the mod's Begin Step, as the game orders them: a press, its release a frame later, and the
button's capture (a popup or hiding the button lets go of it). Simplified: no pointer position (the
pointer on Track is a flag the Track step reads as its `GetHover()`), Enter as one key (no Space, no held keys), and the game's own build screen around the body.
Each scenario runs twice: once with `and`/`or` short-circuiting and once without. The `.ui` itself is checked against the game's own `.ui` files and registered
functions separately; it only runs in the game.
