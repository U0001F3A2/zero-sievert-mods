"""Scenario tests: the mod's real init.script against tools/zsbase.py (a model of the game's base code).

Run:  python -I tests/test_basement.py      (no third-party packages)

Each scenario runs twice: with Catspeak's `and`/`or` short-circuiting, and with both sides always
evaluated (the game's Catspeak may not short-circuit).
These prove the mod's own logic against the model, not the model against the game.
"""

import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import zsbase  # noqa: E402
from zsbase import BED, GARDEN, GYM, KITCHEN, STORAGE, Game, GameAbort  # noqa: E402

STRICT = False
BASEMENT_SLOTS = list(range(7, 15))
# the hatches' prompts, down and up: (English, Korean, Simplified Chinese, Traditional Chinese)
DOWN = ("Climb down to the basement", "지하실로 내려가기", "下到地下室", "往下爬到地下室")
UP = ("Climb up to the bunker", "벙커로 올라가기", "返回地堡", "往上爬回掩體")
LANGUAGES = {"english": 0, "german": 0, "korean": 1, "corean": 1, "chinese_simplified": 2, "chinese_traditional": 3}


def game(**kw):
    kw.setdefault("strict_and_or", STRICT)
    return Game(**kw)


def mine(g):
    return [i for i in g.slot_instances() if i.get("bs_owned")]


def assert_safe(g):
    """No slot instance may point past the arrays (the game aborts); run frames to let sites refresh."""
    n = len(g.G["sl_base_id"])
    for inst in g.slot_instances():
        assert -1 <= inst["slot"] < n, inst
    g.step(61)
    assert g.aborted is None, g.aborted
    assert not g.code_failures, g.code_failures


def assert_ready(g):
    G = g.G
    assert [len(G[k]) for k in ("sl_id", "sl_free", "sl_base_id")] == [15, 15, 15]
    assert G["sl_id"] == list(range(15))
    m = mine(g)
    assert sorted(i["slot"] for i in m) == BASEMENT_SLOTS, [i["slot"] for i in m]
    assert all(i["visible"] is False for i in m)
    assert all(1296 <= i["x"] and i["x"] + 48 <= 1776 and 48 <= i["y"] and i["y"] + 48 <= 304 for i in m)
    assert "bs_down" in g.interact and "bs_up" in g.interact
    assert len(g.solids) == 4 and len(g.lights) == 12
    # the shooting range's lamps; "general" is too weak to see in the bunker's dark
    assert all(l["type"] == "wall_lamp_light" for l in g.lights)
    assert all(1296 < l["x"] < 1776 and 48 < l["y"] < 304 for l in g.lights)
    assert any("basement ready" in line for line in g.logs), g.logs[-5:]
    assert_safe(g)


def slots(g):
    return {s: g.G["sl_base_id"][s] for s in range(len(g.G["sl_base_id"])) if g.G["sl_free"][s] == 2}


# -- scenarios ---------------------------------------------------------------------------------

def t_new_game_and_build():
    g = game()
    g.new_game("A")
    assert_ready(g)
    assert slots(g) == {0: STORAGE, 2: BED}
    # build in the basement with the game's own install path
    assert g.base_build(KITCHEN, 9)
    assert g.base_build(GYM, 14)
    inst9 = [i for i in mine(g) if i["slot"] == 9][0]
    assert inst9["stamped"] and inst9["module"] == KITCHEN
    assert g.saves["A"]["db"]["Base slot"]["9"] == KITCHEN
    assert g.saves["A"]["db"]["Base slot"]["14"] == GYM
    # a raid and back: the room is rebuilt, the slots come back from the save
    g.raid_and_back()
    assert_ready(g)
    assert slots(g)[9] == KITCHEN and slots(g)[14] == GYM
    # the game's uniqueness check still applies across vanilla and basement slots
    assert not g.base_build(KITCHEN, 3)


def t_load_after_restart():
    g = game()
    g.new_game("A")
    g.base_build(GARDEN, 7)
    saves = g.saves
    g2 = game()               # a new game process
    g2.saves = saves
    g2.load("A")
    assert_ready(g2)
    assert slots(g2)[7] == GARDEN
    assert any("base reloaded with 15 slots" in line for line in g2.logs)


def t_switch_saves_and_new_game_leak():
    g = game()
    g.new_game("A")
    g.base_build(KITCHEN, 13)
    g.base_build(GYM, 14)
    g.base_build(GARDEN, 8)
    g.to_menu()
    # a new game in the same process: the game's reset clears 0..12 only; 13..14 keep Kitchen/Gym
    g.new_game("B")
    assert_ready(g)
    assert slots(g) == {0: STORAGE, 2: BED}, slots(g)
    assert g.saves["B"]["db"]["Base slot"]["13"] == -1
    assert any("not built in this save" in line for line in g.logs)
    # save A is untouched
    g.to_menu()
    g.load("A")
    assert_ready(g)
    assert slots(g) == {0: STORAGE, 2: BED, 8: GARDEN, 13: KITCHEN, 14: GYM}


def t_duplicate_module():
    g = game()
    g.new_game("A")
    g.base_build(KITCHEN, 3)
    # the save also lists Kitchen in slot 10 (e.g. edited while the mod was off)
    g.db["Base slot"]["10"] = KITCHEN
    g.db["Base slot occupato"]["10"] = 2
    g.scr_save_skill_and_base = g.scr_save_skill_and_base  # keep
    g.saves["A"]["db"]["Base slot"]["10"] = KITCHEN
    g.saves["A"]["db"]["Base slot occupato"]["10"] = 2
    g.to_menu()
    g.load("A")
    assert_ready(g)
    assert slots(g) == {0: STORAGE, 2: BED, 3: KITCHEN}
    assert g.saves["A"]["db"]["Base slot"]["10"] == -1


def t_mod_off_then_on():
    g = game()
    g.new_game("A")
    g.base_build(KITCHEN, 11)
    saves = g.saves
    # mod disabled: the game only knows 7 slots; Kitchen is not installed; it is put in slot 3
    off = Game(mod_enabled=False)
    off.saves = saves
    off.load("A")
    assert len(off.G["sl_id"]) == 7 and 11 not in slots(off)
    assert off.base_build(KITCHEN, 3)
    off.step(61)
    assert off.aborted is None
    # mod back on: the save still lists Kitchen in slot 11; slot 3 keeps it
    on = game()
    on.saves = off.saves
    on.load("A")
    assert_ready(on)
    assert slots(on) == {0: STORAGE, 2: BED, 3: KITCHEN}


def t_reload_mods_in_hub():
    g = game()
    g.new_game("A")
    g.base_build(GARDEN, 12)
    n_before = len(g.slot_instances())
    g.reload_mods()
    assert len(g.slot_instances()) == n_before          # no second set of slots
    assert any("after a mods reload: yes" in line for line in g.logs)
    assert any("basement ready (built)" in line for line in g.logs[-3:]), g.logs[-3:]
    assert_ready(g)
    g.reload_mods()
    assert len(g.slot_instances()) == n_before
    assert_ready(g)
    assert slots(g)[12] == GARDEN


def t_mod_enabled_while_in_hub():
    # the arrays are 7 long and the hub is already built when the mod first loads
    g = Game(mod_enabled=False, strict_and_or=STRICT)
    g.new_game("A")
    g.mod_enabled = True
    g._boot_mod()
    assert_ready(g)


def t_hatches_and_filter():
    g = game()
    g.new_game("A")
    x, y, r, label, down = g.interact["bs_down"]
    x2, y2, r2, _, _ = g.interact["bs_up"]
    assert (x, y) == (352, 1056) and "basement" in label
    g.env.call(down, "bs_down", None)
    assert g.player == [1356, 168]
    assert ((1356 - x2) ** 2 + (168 - y2) ** 2) ** 0.5 > r2      # lands outside the up hatch's radius
    assert g.filter("is_in_shooting_range", True, 1320, 168) is False
    assert g.filter("is_in_shooting_range", True, 1900, 600) is True
    assert g.filter("is_in_shooting_range", False, 600, 900) is False
    _, _, _, _, up = g.interact["bs_up"]
    g.env.call(up, "bs_up", None)
    assert g.player == [352, 1028]
    assert ((352 - x) ** 2 + (1028 - y) ** 2) ** 0.5 > r      # outside the down hatch's radius
    assert 320 <= 352 <= 368 and 880 <= 1028 <= 1072           # the free floor column beside the slots
    # the hatch visuals: one each, the picture centred on its [F] point, one still frame
    hatches = [i for i in g.instances if i["object"] == "bs_hatch"]
    assert len(hatches) == 2
    centres = sorted(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) for r in (h.drawn_rect() for h in hatches))
    assert centres == [(352, 1056), (1320, 168)], centres
    for h in hatches:
        assert h["image_speed"] == 0 and h["image_index"] == 0
        assert h["image_number"] == 1                     # a one-frame sprite: nothing to flash
        x0, y0, x1, y1 = h.drawn_rect()
        if y0 > 900:                                       # upstairs: inside the dead-end corner
            assert 336 <= x0 and x1 <= 368 and 1040 <= y0 and y1 <= 1072, (x0, y0, x1, y1)
        else:                                              # downstairs: on the basement floor
            assert 1296 <= x0 and x1 <= 1776 and 48 <= y0 and y1 <= 304, (x0, y0, x1, y1)


def labels(g):
    return [g.interact[k][3] for k in ("bs_down", "bs_up")]


def t_prompts_in_every_language():
    for lang, at in LANGUAGES.items():
        g = game(lang=lang)
        g.new_game("A")
        assert_ready(g)
        assert labels(g) == [DOWN[at], UP[at]], (lang, labels(g))


def t_prompts_follow_the_language():
    g = game()
    g.new_game("A")
    for lang, at in list(LANGUAGES.items()) * 2:
        g.switch(lang)
        assert labels(g) == [DOWN[at], UP[at]], (lang, labels(g))
        assert len(g.interact) == 2 and g.interact["bs_down"][:3] == (352, 1056, 20)
    assert_ready(g)                      # no second set of hatches, walls or lights
    assert len([i for i in g.instances if i["object"] == "bs_hatch"]) == 2
    # in a raid and in the menu there are no hatches: nothing is added there
    g._leave_room()
    g.room = "r_raid"
    g.switch("korean")
    assert g.interact == {}
    g._enter_hub()
    assert labels(g) == [DOWN[1], UP[1]]
    g.to_menu()
    g.switch("english")
    assert g.interact == {}


def t_no_prompts_without_a_basement():
    # the basement could be made on one visit and not on the next
    g = game()
    g.new_game("A")
    g.blocked_cells = {("Floor_decoration", 1500, 200)}
    g.raid_and_back()
    assert g.interact == {}
    g.switch("korean")
    assert g.interact == {}


def t_registry_keyed_by_folder():
    g = game(registry_key="basement-slots-folder")
    g.G["Mods_Data"]["Quality of Life"] = {"enabled": True, "mod_name": "Quality of Life",
                                           "event_functions": {"enter_hub": None}}
    g.new_game("A")
    assert_ready(g)
    # during the callback the context was this mod's own entry; the game put the prior one back after
    assert g.G["__Mods_Context_Current"] is None


def t_registry_wraps_functions():
    # if the game stores a wrapper in event_functions, the identity check fails: the named entry must do
    g = game(registry_wraps=True)
    g.new_game("A")
    assert_ready(g)


def t_owner_not_found_still_logs():
    # this mod's entry is under another key and marked disabled: no owner; stop, and still log why
    g = game(registry_key="someone-else", registry_enabled=False)
    g.new_game("A")
    assert not mine(g)
    assert len(g.G["sl_id"]) == 7
    assert any("entry in the mod registry was not found" in line for line in g.logs), g.logs[-3:]
    assert_safe(g)


def t_player_remade_in_same_room():
    # player_create destroys and re-makes the player: enter_hub fires again in the same room
    g = game()
    g.new_game("A")
    g.base_build(KITCHEN, 9)
    g.spawn_player()
    for light in g.lights:               # the hideout culls lights far from the player
        light["deactivated"] = True
    g.spawn_player()
    assert_ready(g)                      # still 8 slots, 4 walls, 12 lights
    assert slots(g)[9] == KITCHEN


def t_rebuild_after_reload_when_a_slot_is_freed():
    # mods reloaded mid-room after the save changed under the mod: the freed slot is re-laid at once
    g = game()
    g.new_game("A")
    g.base_build(KITCHEN, 3)
    g.G["sl_free"][10] = 2
    g.G["sl_base_id"][10] = KITCHEN
    g.base_slots_rebuild()
    inst10 = [i for i in mine(g) if i["slot"] == 10][0]
    assert inst10["stamped"]
    g.reload_mods()
    assert not inst10["stamped"]         # re-laid as empty by the mod's rebuild
    assert slots(g) == {0: STORAGE, 2: BED, 3: KITCHEN}
    assert_ready(g)


def t_spawn_in_basement():
    g = game()
    g.new_game("A")
    g.spawn_xy = (1400.0, 168.0)        # quit while in the basement
    g.to_menu()
    g.load("A")
    assert_ready(g)
    assert g.player == [1400.0, 168.0]   # stays: the basement is there


def t_rescue_when_basement_cannot_be_made():
    g = game(blocked_cells=[("Floor_decoration", 1500, 200)])
    g.spawn_xy = (1400.0, 168.0)
    g.new_game("A")
    assert not mine(g)
    assert g.player == [352.0, 1028.0]   # brought up to the bunker
    assert any("moved up to the bunker" in line for line in g.logs)
    g2 = game(no_bridge=True)
    g2.spawn_xy = (1400.0, 168.0)
    g2.new_game("A")
    assert g2.player == [352.0, 1028.0]


def t_patched_game_refused():
    g = game(patched_slots=15)
    g.new_game("A")
    assert not mine(g)
    assert any("already has 15 slots" in line for line in g.logs)
    assert_safe(g)


def t_other_slot_count_refused():
    g = game(patched_slots=13)
    g.new_game("A")
    assert not mine(g)
    assert any("unexpected slot count 13" in line for line in g.logs)
    assert len(g.G["sl_id"]) == 13


def t_no_bridge():
    g = game(no_bridge=True)
    g.new_game("A")
    assert not mine(g)
    assert len(g.G["sl_id"]) == 7
    assert any("GML interface was not found" in line for line in g.logs)
    assert_safe(g)


def t_copy_on_write_arrays():
    g = game(cow_arrays=True)
    g.new_game("A")
    assert any("writing in place did not stick" in line for line in g.logs)
    assert_ready(g)


def t_area_not_empty():
    g = game(blocked_cells=[("Floor_decoration", 1500, 200)])
    g.new_game("A")
    assert not mine(g)
    assert "bs_down" not in g.interact
    assert any("not empty" in line for line in g.logs)
    # the arrays are grown (basement modules still count) but no slot instance exists
    assert len(g.G["sl_id"]) == 15
    assert_safe(g)


def t_abort_model_works():
    """The model must abort like the game when a slot instance points past the arrays."""
    g = Game(mod_enabled=False)
    g.new_game("A")
    inst = g.instance_create_depth(1344, 80, 0, g.object_index("obj_base_parent"))
    inst["slot"] = 14   # after a new game sl_base_id is 13 long (the reset writes 0..12): 13+ is out of range
    try:
        g.step(2)
    except GameAbort:
        return
    raise AssertionError("expected the model to abort")


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("t_")]


def main():
    global STRICT
    failed = 0
    total = 0
    for strict in (False, True):
        STRICT = strict
        for t in TESTS:
            total += 1
            name = "%s [%s]" % (t.__name__, "and/or both sides" if strict else "and/or short-circuit")
            try:
                t()
                print("PASS", name)
            except Exception:
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    print("%d/%d passed" % (total - failed, total))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
