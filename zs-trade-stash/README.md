# Trade From Stash

ZERO Sievert mod (game 1.5.2, Mod API 5). Sell straight from your stash at any hideout trader.

On a trade screen, buttons beside your bag switch it between **Bag** and your stash tabs. Sell from the
tab as you would from the bag. What you buy while a tab is shown goes into that tab.

- Every item stays the item it was: position, wear, ammo, attachments and the amount in a filled
  container, whatever its size.
- Clear the sell and buy tables before you change tabs.
- Taking items into a container with Collect is off while a tab is shown.
- You need at least one piece of gear equipped.
- Changing tabs saves the game, so there can be a short hitch.
- It switches itself off if Sell from Stash is enabled. That mod (1.0.1) rebuilds items and cuts
  filled containers to one stack.
- Its text follows the game's language: Korean (also with the Vanilla Korean Translation Revision
  mod), Simplified and Traditional Chinese, and English for the rest.

## How it works

The tab is shown as copies in the bag's grid and never goes through StashSetPage or InventoryAdd, which
clamp containers to one stack. While a tab is shown the save carries a mark and a copy of the bag. If
the game ends at that moment, the next load puts the bag and the tab right.

## Test

    python -B -m unittest discover -s tests

The tests run the mod's script against a model of the game. They do not run the game.

## Changelog

**0.1.3**

- Added Traditional Chinese text.

**0.1.2**

- Added Simplified Chinese text and polished the Korean.

**0.1.1**

- Korean text also shows with the Vanilla Korean Translation Revision mod.

**0.1.0**

- First version.
