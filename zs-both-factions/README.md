# Both Factions (No Patch)

Join the Green Army and the Crimson Corporation in one ZERO Sievert save. A normal mod for the regular
(compiled) build: no `.bat`, no `data.win` patch. It replaces Dual Factions (Workshop 3858047730).

| Dual Factions feature | Here |
|---|---|
| Join both, 450 reputation each | same |
| No permanent loss from shooting their soldiers | same |
| Old one-sided save raised to 260 | same |
| Either armor counts as the uniform | same |
| Zakov outpost and mall conflicts | same result, by hiding quest flags for a few frames; in co-op when every player has the mod |
| The War patrol weights | left out: 1.5.2 takes patrols from roaming.json, and both sides already spawn |

## Install
Back up `%LOCALAPPDATA%\ZERO_Sievert`, copy `mod` to `<game>\Mods\Both Factions (No Patch)\`, turn it on in the
mod manager and turn Dual Factions off.

## First test in the game
1. Load the save, then read `%LOCALAPPDATA%\ZERO_Sievert\mod_logs\both_factions_np.log`. It should say
   `loaded v0.3.0` and then `loaded: Green Army ... Crimson ...`, with no `stopped:` line.
2. Join one side at 450. The other side's reputation must stay where it was.
3. Turn in a quest or trade with the other side: its reputation must go up.
4. At 450, talk to the other leader: the Join row shows and joining works. Both leaders are in the hideout; the
   Crimson one is in the bunker that opens after the quest New arrivals.

## Co-op
Every machine builds the raid map itself from the host's list of the squad's quests. The mod hides the same flags
on every machine, so the maps match. Each player's mod announces itself in the hideout (player state `map_rule`), and
the host switches the map changes on (shared state `map_rule`) only when everyone has the same rule. Joining and
reputation stay each player's own. The log says `co-op: everyone has the mod, the map changes are on` or why not.
First co-op test: look for that line in the host's log, then raid the mall or Zakov together with clashing quests and
check that neither player sees the game's "MAP DESYNC" warning.

## ZS+ and the Left Behind
ZS+ 1.9.9 has its own rules for a player in several factions. It uses them for mods with "Dual Faction" in the name; this
mod switches the same rules on and shares its two memberships. Joining, reputation, uniforms and the two map spots are
then ZS+'s work. This mod still hides clashing quest flags for the map, and undoes the cut to 249 that ZS+ gives rival
factions while its answer is briefly "no". The log says `ZS+ found: it runs the factions`.
It relies on two of ZS+'s internal globals (`zsmp_dfc`, `zsmp_dfm`). If a ZS+ update renames them, this mod goes back to
leaving the Left Behind alone. Written from reading ZS+ 1.9.9 and tested in the model only, never in a game with ZS+.

## Limits
- A third faction from another mod is left alone, with all reputation and the cap, while it is the joined one. The
  exception is ZS+ 1.9.9 or later (see above).
- A player without the mod who joins as a spectator while the squad is in a raid with clashing quests can see another
  building at those two spots.
- Before removing the mod, step away from the faction leaders and save. Beside a leader you haven't joined, the
  game saves "no faction".
- In the raid where an ending is chosen, the reputation cap is the game's own.

## Tests
`python -I tests/test_factions.py` (scenarios) and `python -I tests/mutants.py` (deliberate breaks). They run the real
script against a model written from the game's disassembly. They do not prove the model matches the game.
