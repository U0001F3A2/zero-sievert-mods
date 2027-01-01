# Scroll Everything

ZERO Sievert mod (game 1.5.2, Mod API 5). The mouse wheel turns the pages and tabs you had to click.

| Screen | Pointer over | The wheel |
|---|---|---|
| Stash | the stash or its page tabs | previous / next page |
| Workbench | the categories | previous / next category |
| Workbench | the recipes | pages, then on into the next category |
| Trader | the shelf tabs | previous / next shelf that has something |
| PDA | the tab keys or the title line | previous / next tab |

The trader's shelf, quests, dialogue and settings already scroll in the game and work as before.
It stops at the first and last page (the PDA goes round, as its Q and E keys do).

Nothing happens while a mouse button is down, an item is dragged, a menu is open or the pointer is on
another mod's panel. Changing pages rebuilds the grid from the save, so an item in the air would be lost.

It makes the same calls as the clicks and replaces no game file, so it works beside Quality of Life.
Co-op: only the player who wants it needs it.

## Other mods

The mod looks for the real tabs and grids on the screen, so tabs another mod moves or adds are followed.
A screen another mod has replaced is left alone, and so is a page that mod's own wheel has just turned.

- Checked by reading their code: the scripted Workshop mods installed here (Quality of Life, Stack All,
  Quick Stash Container, Weight & Carry Tweaker, Attachment Tracker, Key Pouch and others) and our own.
- Not checked: ZS+ (3825131148). It patches the game and has its own workbench and stash windows. A ZS+
  window drawn over the stash without telling the game would not stop the wheel behind it.

## First test in the game

1. Load a save. `%LOCALAPPDATA%\ZERO_Sievert\mod_logs\scroll_everything.log` should say `ready`.
2. Scroll on each screen in the table. The log gets a `probe:` line for the first turns.
3. Pick an item up from the stash and scroll while holding it: the page must stay.

## Test

    python -B -m unittest discover -s tests

The tests run the mod's script against a model of the game. They do not run the game.

## Changelog

**0.1.1**

- Added Traditional Chinese text.

**0.1.0**

- First version.
