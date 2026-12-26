# Basement Slots (No Patch)

A ZERO Sievert 1.5.1 mod that adds a basement to the hideout with **8 more base-module slots**.
There is no data.win patch and no `.bat`. It is a normal mod that you turn on in the game's mod manager.

- **Hatch:** "[F] Climb down to the basement" is in the dead-end corner of the base wing, beside the
  bottom-right module slot. In the basement, "[F] Climb up to the bunker" takes you back.
- **Slots:** the basement has 2 rows of 4 slots, each with the game's own supply pile. Walk up to one
  and use the normal build screen to build, upgrade, uninstall or put back a module.
- **Effects:** modules in the basement work like modules anywhere else in the base.
- **Languages:** its text follows the game's language: Korean (also with the Vanilla Korean Translation Revision
  mod), Simplified Chinese, and English for the rest.

## Limits

- **3 slots stay empty.** There are 12 module types and each can be installed only once. Storage is
  fixed in slot 0. That leaves 11 modules for 14 free slots.
- **Co-op is untested.** The mod is marked `coop="required"`, so every player needs it.
- **Other slot mods.** It refuses to start if the game already has more than 7 slots, for example
  "Hideout Basement" (Workshop 3858146652) or "Extra Base Slots" (3855146354) after their `.bat`
  patch. Use one or the other.
- **Removing the mod.** Climb up to the bunker first. The game saves where you stand in the hideout,
  and without the mod the basement area is an empty, closed-off space. (While the mod is on but
  can't set the basement up, it moves you up to the bunker itself.) Modules in the basement go back
  to uninstalled. Their levels are kept, and the game puts a built module back for free. The save
  card's module count may still include them, because the game never deletes slot keys from the
  save.
- **PDA map.** In the basement, your marker on the PDA's bunker map goes off the top of the map.
- **A bed in the basement.** You wake up beside it, down in the basement.
- **Pets.** Pets stay upstairs because they don't use the hatch, so a garden in the basement is out
  of their reach.
- **Other mods.** Mods that listen for `base_module_built` or `base_module_uninstalled` will now
  see slot numbers 7 to 14.

## Install

1. Back up your saves: copy `%LOCALAPPDATA%\ZERO_Sievert` somewhere safe.
2. Copy the `mod` folder to `<game>\Mods\Basement Slots (No Patch)\`. The folder holds
   `init.script`, `meta.ini` and `icon.png`.
3. Start the game, open the mod manager, turn on **Basement Slots (No Patch)**, and restart if asked.

## First test (on a throwaway save)

1. Start a new game, or load a save you can afford to lose, and go to the hideout.
2. Check that a hatch is in the dead-end corner beside the bottom-right module slot, then press [F]
   on it.
3. In the basement, check for 8 supply piles in 2 rows, a lit room and walls you can't walk through.
4. Build or put back a module on one of the piles. It should show up and work, for example a bed
   for sleeping or a kitchen for cooking.
5. Do a raid and come back. The module should still be there.
6. Quit to the menu, reload, and check the module is still there.
7. Send `%LOCALAPPDATA%\ZERO_Sievert\mod_logs\basement_slots_np.log`. It records every step and
   the reason if the mod stopped.

If anything goes wrong, the mod stops and writes the reason to that log. Turn it off and restore
your backup.

## How it works

The game keeps base slots in three global arrays (`sl_id`, `sl_free`, `sl_base_id`, 7 entries
each) and places one `obj_base_parent` instance per slot in the hideout room. Saving and loading
loop over the array length. On entering the hideout, the mod:

1. Gets the game's GML interface (`__katspeak_get_gml_interface`), the same way the Quality of
   Life mod does.
2. Grows the three arrays to 15 entries. It never overwrites an entry, and it checks the result by
   reading the arrays back.
3. Reloads the base from the save so slots 7–14 are read.
4. Frees a basement slot whose module is in another slot too, or has level 0 (never built in this
   save). Level 0 is what a new game leaves behind in slots 13–14, because the game's new-game
   reset only clears slots 0–12.
5. Paints the basement floor in an unused corner of the hideout room. It checks first that the
   area is empty and stops if it isn't. It also adds walls and lights.
6. Creates 8 slot instances (slots 7–14). This happens only once the arrays are long enough,
   because the game closes if a slot points past them. Each slot lays out its furniture on its
   first step, like the game's own. The mod never forces a rebuild while the room is still being
   made: the game's rebuild needs an object the room only creates afterwards.
7. Adds the two hatches.

## Development

- `tools/catspeak.py`: an offline Catspeak interpreter (from the Shared Stash mod).
- `tools/zsbase.py`: a model of the game's base code (`lista_base`, `base_load`, `base_reset`,
  `scr_save_skill_and_base`, the slot bound check that closes the game, the build-site refresh),
  written from the game's bytecode.
- `tests/test_basement.py`: 24 scenarios, each run with and without `and`/`or` short-circuiting.
  - The scenarios are: new game, build, raid; restart and load; switching saves and the new-game
    leak; duplicate modules; mod off then on; mods reload in the hideout; mod turned on while in
    the hideout; hatches and the shooting-range filter; the registry keyed by folder name; the
    registry storing wrapped functions; the mod's own registry entry missing (it still logs); a
    patched game; another slot count; no GML interface; arrays that copy on write; a blocked
    area; the player re-made in the same room (with far lights switched off); a rebuild after a
    mods reload; spawning in the basement; the prompts in each
    language, after a switch, and with no basement; the move up when the basement can't be set up; and a
    check that the model closes on a bad slot.
  - The model also fails a rebuild run while the room is still being made, as the game does.
  - 16 deliberate breakages of the mod are each caught by at least one scenario.
  - Run them with `python -I tests/test_basement.py`.
  - The tests prove the mod's logic against the model. Only a run in the game proves the model.
- `tools/make_icon.py`: writes `mod/icon.png`.
