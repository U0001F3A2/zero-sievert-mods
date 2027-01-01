# Hideout Auto Collect

ZERO Sievert mod (game 1.5.2, Mod API 5). The daily output of the Forge, Garden, Ammo and Scavenger modules goes into the
stash by itself. Extra module slots from other mods count too.

1. The game makes the module's crate with its own code, hidden, so amounts and other mods' bonuses are the game's.
   The module's "taken" flag is set once the items are safe in the save.
2. Each item goes into a matching filled container (scrap box, ammo pack), else onto matching stacks, else to the first
   free place on any stash tab, turned if it has to be.
3. **Stash full:** the items stay with their module, stacked, in a store as big as the crate (8 x 11 cells). They move on
   when the inventory closes or within 10 seconds of there being room.
4. **Module full too:** what doesn't fit is lost. The oldest items stay. The notice and the log say what was lost.

It runs in your own hideout, a moment after you arrive, after the 07:00 restock, and never while the inventory is open.
Pressing [F] yourself still works.

**Days away.** The game only remembers "collected or not", so after three days in a raid one crate per module is waiting, not
three. That is the default here too. The option **Missed days** (title screen, Extras page, off at first) gives the other
days as well, up to 7 per module. It counts the 07:00s since your last visit, from the moment it is switched on. It is your
own setting, kept on this PC.

## Limits
- Co-op: everyone collects from their own modules into their own stash, as in the game. A guest gets no missed days: the
  clock there is the host's.
- The stores can't be opened: make room in the stash. Empty them before removing the mod, or the items stay unseen in the save.
- Opening a crate by hand gives a little looting XP. This doesn't.
- Not together with mods that collect module output themselves (Base Auto Collect, Daily Collection): whichever is first gets it.
- A stash tab holding an item whose mod is off gets no new stacks placed on it.

## First test in the game
1. `%LOCALAPPDATA%\ZERO_Sievert\mod_logs\hideout_auto_collect.log`: `ready`, then `module 8: N stacks collected` and `stored ...`.
2. Check the stash and that no crate is left on the floor. The modules offer no [F] until 07:00.
3. Sleep past 07:00: it happens again. Fill the stash and sleep: the notice says items wait. Make room: they come.

## Tests
`python -B -m unittest discover -s tests` and `python -B tests/mutants.py` (deliberate breaks). They run the real script
against a model written from the game's bytecode, not the game.
