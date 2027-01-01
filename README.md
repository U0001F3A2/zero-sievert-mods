# ZERO Sievert mods

Source code of my ZERO Sievert mods (Mod API 5). To play with them, subscribe on the Steam Workshop.

| Mod | What it does | Source |
|---|---|---|
| [Module Reinforcement](https://steamcommunity.com/sharedfiles/filedetails/?id=3859785591) | Keep upgrading base modules past their last level | [zs-module-reinforce](zs-module-reinforce) |
| [Field Scrap](https://steamcommunity.com/sharedfiles/filedetails/?id=3859779943) | Better scrapping during a raid | [zs-field-scrap](zs-field-scrap) |
| [Quick Stack](https://steamcommunity.com/sharedfiles/filedetails/?id=3861075056) | Put your bag's loot into the stash with one key | [zs-quickstack](zs-quickstack) |
| [Shared Stash (Co-op)](https://steamcommunity.com/sharedfiles/filedetails/?id=3859330434) | One stash for the whole squad | [zs-shared-stash](zs-shared-stash) |
| [Trade From Stash](https://steamcommunity.com/sharedfiles/filedetails/?id=3861768791) | Sell straight from your stash | [zs-trade-stash](zs-trade-stash) |
| [Hideout Auto Collect](https://steamcommunity.com/sharedfiles/filedetails/?id=3867950652) | The base modules' daily output goes into the stash by itself | [zs-auto-collect](zs-auto-collect) |
| [Scroll Everything](https://steamcommunity.com/sharedfiles/filedetails/?id=3864599854) | Turn stash pages, workbench, trader and PDA tabs with the mouse wheel; sort buttons on open bodies and crates | [zs-scroll](zs-scroll) |
| [Basement Slots (No Patch)](https://steamcommunity.com/sharedfiles/filedetails/?id=3859430005) | 8 more base module slots | [zs-hideout-basement](zs-hideout-basement) |
| [Both Factions (No Patch)](https://steamcommunity.com/sharedfiles/filedetails/?id=3863133603) | Join both factions in one save, and the Left Behind with ZS+ | [zs-both-factions](zs-both-factions) |

The mods show Korean (also with the Vanilla Korean Translation Revision mod), Simplified Chinese, Traditional Chinese or English, following
the game's language setting.

The code here can be newer than the Workshop version. Shared Stash 1.4.0 is not released yet.

## Bug reports

Open an issue with the mod's version, your other mods, and the mod's log from
`%LOCALAPPDATA%\ZERO_Sievert\mod_logs`. Say whether you were in co-op, and as host or guest.

## Development

Each mod's `mod` folder is what goes in the game's `Mods` folder. The tests run the real mod scripts in a small
Catspeak interpreter (`tools/catspeak.py`) against a Python model of the game. They need Python 3 only, not the
game, and they can't prove that the model matches the game. Each mod's README has the command.

Module Reinforcement's tests also need data read out of the game, which is not included.

## License

[MIT](LICENSE), except the BoldPixels font in `zs-shared-stash/mod/fonts`: BoldPixels (unmodified) by
[YukiPixels](https://yukipixels.itch.io/boldpixels), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Game text, names and numbers quoted here, and the parts of `mr_site_built.ui` and of `zs-scroll/mod/ui` that follow the game's own screen files,
belong to the makers of ZERO Sievert and are not covered by the MIT license.

Thanks to Stupidboy's Quality of Life mod, which showed how a mod can reach the game's own functions.

These are unofficial fan mods, not affiliated with the makers of ZERO Sievert.
