"""Scenario tests: the mod's real init.script against tools/zslv.py (a model of the game's code).

Run:  python -I tests/test_reinforce.py      (no third-party packages)

Each scenario runs twice: with Catspeak's `and`/`or` short-circuiting, and with both sides always
evaluated (the game's Catspeak may not short-circuit). The expected values come from this file's own
reading of the design (oracle below) and the game's numbers in tests/data, not from the mod's table.
These prove the mod's logic against the model, not the model against the game.
"""

import math
import os
import re
import subprocess
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import zslv  # noqa: E402
from zslv import KITCHEN, LSF, LSF_DEFAULTS, MATERIALS, SCAVENGER, STORAGE, VANILLA_MAX, Game  # noqa: E402

STRICT = False
RHO = 0.75
MEDICAL, BED, RECYCLING, GYM, RANGE, FORGE, GARDEN, AMMO, WORKSHOP = 1, 3, 5, 6, 7, 8, 10, 11, 12
FULL = {m: VANILLA_MAX[m] for m in range(1, 13)}
# the 7 hideout slots and 8 basement slots (Basement Slots mod): every module installed
ALL_IN = {0: STORAGE, 1: MEDICAL, 2: BED, 3: KITCHEN, 4: GYM, 5: SCAVENGER, 6: WORKSHOP,
          7: RECYCLING, 8: RANGE, 9: FORGE, 10: GARDEN, 11: AMMO}
HUB7 = {0: STORAGE, 1: MEDICAL, 2: BED, 3: KITCHEN, 4: GYM, 5: SCAVENGER, 6: WORKSHOP}
RICH = {m: 100000 for m in MATERIALS}


def game(**kw):
    """The scenarios below the build-screen block run without ui/mr_site_built.ui: the [F] rows."""
    kw.setdefault("strict_and_or", STRICT)
    kw.setdefault("mod_ui_file", False)
    return Game(**kw)


def S(E):
    return sum(RHO ** j for j in range(1, E + 1))


def row_values(m):
    """[(index, op, top_eff, prev_eff, default)] of module m's top vanilla level."""
    top = VANILLA_MAX[m]
    prev = {r[0]: r for r in LSF[str(m)].get(str(top - 1), [])}
    out = []
    for idx, op, v in LSF[str(m)][str(top)]:
        d = LSF_DEFAULTS[idx]
        top_eff = d + v if op == "+=" else v
        if idx in prev:
            prev_eff = d + prev[idx][2] if op == "+=" else prev[idx][2]
        else:
            prev_eff = d
        out.append((idx, op, top_eff, prev_eff, d))
    return out


def reinforced(top_eff, prev_eff, d, E):
    """The design: grow continues the last step, a multiplier below 1 shrinks geometrically, 75% per step."""
    if E <= 0 or top_eff == prev_eff:
        return top_eff
    if d == 1 and top_eff < prev_eff:
        if top_eff <= 0:
            return top_eff
        return top_eff * (top_eff / prev_eff) ** S(E)
    return top_eff + (top_eff - prev_eff) * S(E)


class Want(list):
    """sk_k as the readers should see it, and the carry limit (max_weight) the player should have."""
    carry_limit = None


def oracle(levels, installed, E, status=(1, 1, 1)):
    """Vanilla, with each installed top-level module's bonus at +E; the carry limit follows sk_k[1]."""
    full = _reinforced(levels, installed, E, status)
    want = Want(full)
    want.carry_limit = zslv.BASE_CARRY + full[1]
    return want


def _reinforced(levels, installed, E, status):
    g = Game(mod_enabled=False, slots=15)
    g.G["base_lvl"] = [0.0] * 13
    for m, lv in levels.items():
        g.G["base_lvl"][m] = float(lv)
    for s, m in installed.items():
        g.G["sl_base_id"][s] = float(m)
        g.G["sl_free"][s] = 2.0
    g.lista_skill_factor()
    sk = g.G["sk_k"]
    for s, m in installed.items():
        if levels.get(m) != VANILLA_MAX[m] or E.get(m, 0) <= 0 or m == STORAGE:
            continue
        for idx, op, top_eff, prev_eff, d in row_values(m):
            e = reinforced(top_eff, prev_eff, d, E[m])
            if op == "+=":
                sk[idx] += e - top_eff
            else:
                sk[idx] = e
    for oo in range(3):
        t = zslv.STATUS_TARGETS[oo]
        if status[oo] == 0:
            sk[t] += zslv.STATUS_F1[oo][0] * sk[72]
        elif 2 <= status[oo] <= 4:
            sk[t] += zslv.STATUS_F1[oo][status[oo]] * sk[73]
    return list(sk)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def diff(seen, want):
    return [(i, want[i], seen[i]) for i in range(len(want)) if not close(seen[i], want[i])]


def gdiff(g, want):
    """What the readers see differs from `want`: sk_k entries, and the player's carry limit."""
    out = diff(g.seen, want)
    if want.carry_limit is not None:
        limit = want.carry_limit + g.mods_api5_player_mod_sum("carry_weight")
        if not close(g.player["max_weight"], limit):
            out.append(("max_weight", limit, g.player["max_weight"]))
        if not close(g.jogger_limit, want.carry_limit):          # the Jogger perk's own reading
            out.append(("jogger", want.carry_limit, g.jogger_limit))
    return out


def setup(E=None, levels=FULL, installed=HUB7, items=RICH, pages=12, slots=None, status=None, **kw):
    """A save with these modules, its reinforcements already stored, loaded into the hub."""
    if slots is None:
        slots = 15 if max(installed) >= 7 else 7
    g = game(slots=slots, **kw)
    g.new_game("a", levels=levels, installed=installed, items=items, pages=pages)
    for m, e in (E or {}).items():
        g.files["plus_%d" % m] = float(e)
    if status is not None:
        g.G["status_state_now"] = [float(x) for x in status]
    g.save()
    g.load("a")
    g.step(3)
    return g


def top_recipe(m):
    return zslv.recipe_materials(m, VANILLA_MAX[m] - 1)


def cost(m, nxt):
    return [(item, math.ceil(q * 1.5 ** nxt)) for item, q in top_recipe(m)]


def slot_of(g, m):
    return [s for s, b in enumerate(g.G["sl_base_id"]) if b == m][0]


def buy(g, m):
    """Press [F] twice at module m's slot (arm, then confirm)."""
    k = "mr_slot_%d" % slot_of(g, m)
    g.step(31)
    assert k in g.interact, (k, g.rows())
    g.press(k)
    g.step(1)
    g.press(k)
    g.step(2)


def quiet(g):
    assert g.code_failures == [], g.code_failures
    assert g.mod("ml_state") == "on", (g.mod("ml_state"), g.logs)


# ---------------------------------------------------------------------------------------------
def t_table_matches_game_data():
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "gen_table.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def t_formula_diminishes_and_stays_bounded():
    g = setup()
    table = g.mod("ml_table")
    value = g.mod("ml_value")
    for m in range(1, 13):
        for row in table[m]["rows"]:
            kind, prev, top = row[5], row[3], row[4]
            vals = [g.env.call(value, row, float(E)) for E in range(0, 80)]
            assert close(vals[0], top)
            if kind == "flat":
                assert all(v == top for v in vals), (m, row)
                continue
            steps = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
            sign = 1 if top > prev else -1
            assert all(s * sign > 0 for s in steps[:40]), (m, row, steps[:5])
            assert all(abs(steps[i + 1]) < abs(steps[i]) for i in range(30)), (m, row)  # diminishing
            assert close(steps[0], (top - prev) * RHO) or kind == "shrink", (m, row, steps[0])
            if kind == "grow":
                assert all(abs(v - top) < 3 * abs(top - prev) for v in vals), (m, row)
            else:
                assert all(0 < v < top for v in vals[1:]), (m, row)
                assert all(v > top * (top / prev) ** 3 for v in vals), (m, row)


def t_no_reinforcement_is_vanilla():
    g = setup(installed=ALL_IN)
    g.step(40)
    assert gdiff(g, oracle(FULL, ALL_IN, {})) == []
    assert len(g.rows()) == 12   # every module can be reinforced
    quiet(g)


def t_every_module_at_plus_1_2_7_and_basement_slots():
    for E in (1, 2, 7):
        Es = {m: E for m in range(1, 13)}
        g = setup(E=Es, installed=ALL_IN, status=(0, 2, 4))
        g.step(20)
        assert gdiff(g, oracle(FULL, ALL_IN, Es, status=(0, 2, 4))) == [], E
        assert gdiff(g, oracle(FULL, ALL_IN, {}, status=(0, 2, 4))) != []
        quiet(g)


def t_values_hold_without_piling_up():
    Es = {MEDICAL: 3, GYM: 2, RECYCLING: 4, RANGE: 1, KITCHEN: 2}
    g = setup(E=Es, installed=ALL_IN, status=(0, 1, 3))
    want = oracle(FULL, ALL_IN, Es, status=(0, 1, 3))
    for _ in range(5):
        g.step(37)
        assert gdiff(g, want) == []
    # a room where the controller does not rebuild sk_k: the adds must not pile up either
    real = g.controller_begin
    g.controller_begin = lambda: None
    for _ in range(4):
        g.step(13)
        assert gdiff(g, want) == []
    g.controller_begin = real
    g.step(5)
    assert gdiff(g, want) == []
    quiet(g)


def t_status_change_follows_each_frame():
    g = setup(E={KITCHEN: 3}, installed=ALL_IN, status=(1, 1, 1))
    for st in ((0, 0, 0), (2, 3, 4), (4, 1, 0), (1, 1, 1)):
        g.G["status_state_now"] = [float(x) for x in st]
        g.step(1)
        want = oracle(FULL, ALL_IN, {KITCHEN: 3}, status=st)
        assert diff(g.seen, want) == [], st
        g.step(31)
        assert gdiff(g, want) == [], st
    quiet(g)


def t_kitchen_without_status_arrays():
    g = setup(E={KITCHEN: 2}, installed=ALL_IN, status_arrays=False)
    g.step(20)
    want = oracle(FULL, ALL_IN, {KITCHEN: 2})
    for i in (56, 57, 72, 73):
        assert close(g.seen[i], want[i]), i
    assert any("status-effect arrays" in line for line in g.logs), g.logs
    quiet(g)


def t_player_before_controller_in_hub_still_works():
    g = setup(E={GYM: 2, MEDICAL: 1}, hub_order=["player", "controller", "helpers"])
    g.step(40)
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2, MEDICAL: 1})) == []
    quiet(g)


def t_controller_last_switches_off_harmlessly():
    g = setup(E={GYM: 2, MEDICAL: 1, SCAVENGER: 2}, hub_order=["player", "helpers", "controller"])
    van = oracle(FULL, HUB7, {})
    for _ in range(12):
        g.step(1)
        assert diff(g.seen, van) == []
    g.step(31)
    assert gdiff(g, van) == []                               # the carry limit is vanilla again too
    assert g.mod("ml_state") == "stopped"
    assert any("frame order" in line for line in g.logs), g.logs
    assert g.rows() == {}
    assert g.G["chest_data"]["base_scav"] == zslv.SCAV_VANILLA   # switched off: vanilla crate chances
    assert g.code_failures == []


def t_error_in_begin_step_switches_off_once():
    g = setup(E={GYM: 2})
    g.G["sk_k"] = g.G["sk_k"][:40]   # a game where sk_k is shorter: the write fails
    real = g.lista_skill_factor
    g.lista_skill_factor = lambda: None
    g.step(10)
    assert len(g.code_failures) == 1, g.code_failures
    assert g.mod("ml_state") == "stopped"
    assert any("stopped with an error" in line for line in g.logs), g.logs
    g.lista_skill_factor = real


def t_purchase_arms_then_pays_exact_cost():
    g = setup(items=dict(RICH))
    before = dict(g.items)
    k = "mr_slot_%d" % slot_of(g, GYM)
    g.press(k)
    assert g.items == before                       # the first press only shows the cost
    assert "Press again" in g.toasts[-1], g.toasts
    for item, q in cost(GYM, 1):
        assert ("x%d" % q) in g.toasts[-1], (item, q, g.toasts[-1])
    g.step(31)
    assert g.rows()[k].startswith("Confirm: reinforce Gym to +1"), g.rows()[k]
    g.press(k)
    for item, q in cost(GYM, 1):
        assert before[item] - g.items[item] == q, (item, q)
    assert g.files["plus_%d" % GYM] == 1
    g.step(31)
    assert g.rows()[k] == "Reinforce Gym to +2"
    before = dict(g.items)
    g.press(k)
    g.press(k)
    for item, q in cost(GYM, 2):
        assert before[item] - g.items[item] == q, (item, q)
    assert g.files["plus_%d" % GYM] == 2
    g.step(3)
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2})) == []
    assert "reinforced to +2" in g.toasts[-1]
    quiet(g)


def t_confirmation_expires():
    g = setup()
    k = "mr_slot_%d" % slot_of(g, BED)
    before = dict(g.items)
    g.press(k)
    g.step(601)
    g.press(k)        # too late: shows the cost again
    assert g.items == before
    assert g.files.get("plus_%d" % BED, 0) == 0
    g.press(k)
    assert g.files["plus_%d" % BED] == 1
    quiet(g)


def t_short_of_materials_takes_nothing():
    need = dict(cost(MEDICAL, 1))
    items = dict(RICH)
    first = next(iter(need))
    items[first] = need[first] - 1
    g = setup(items=items)
    k = "mr_slot_%d" % slot_of(g, MEDICAL)
    for _ in range(3):
        g.press(k)
    assert g.items == items
    assert g.files.get("plus_1", 0) == 0
    assert "needs" in g.toasts[-1] and ("%d/%d" % (need[first] - 1, need[first])) in g.toasts[-1], g.toasts
    g.step(31)
    assert not g.rows()[k].startswith("Confirm")
    quiet(g)


def t_many_levels_no_ceiling():
    inst = dict(HUB7)
    inst[6] = FORGE
    g = setup(installed=inst)
    before = dict(g.items)
    for n in range(1, 16):
        buy(g, FORGE)
        assert g.files["plus_%d" % FORGE] == n
        assert gdiff(g, oracle(FULL, inst, {FORGE: n})) == [], n
    for item, q in top_recipe(FORGE):
        assert before[item] - g.items[item] == sum(math.ceil(q * 1.5 ** n) for n in range(1, 16)), item
    assert g.seen[63] > 6.9 and g.seen[63] < 7.0, g.seen[63]
    assert "mr_slot_6" in g.rows() and g.rows()["mr_slot_6"] == "Reinforce Forge to +16"
    quiet(g)


def t_storage_pages_up_to_14():
    g = setup(pages=12)
    k = "mr_slot_0"
    buy(g, STORAGE)
    assert g.G["storage_slot_unlocked"] == 13 and g.db["storage_slot_now"] == 13
    buy(g, STORAGE)
    assert g.G["storage_slot_unlocked"] == 14
    g.step(31)
    assert k not in g.rows()
    g.press_ok = False
    assert g.files["plus_2"] == 2
    quiet(g)


def t_storage_costs_its_own_top_recipe():
    g = setup(pages=12)
    before = dict(g.items)
    buy(g, STORAGE)
    for item, q in cost(STORAGE, 1):
        assert before[item] - g.items[item] == q


def t_below_top_level_nothing():
    levels = dict(FULL)
    levels[GYM] = 1
    g = setup(E={GYM: 3}, levels=levels)
    g.step(40)
    assert gdiff(g, oracle(levels, HUB7, {})) == []
    assert "mr_slot_%d" % slot_of(g, GYM) not in g.rows()
    quiet(g)


def t_assigned_but_not_occupied_slot():
    """A slot that names a module but is not occupied (sl_free != 2) gives no bonus in the game: none here."""
    g = setup(E={GYM: 2, MEDICAL: 1})
    g.G["sl_free"][4] = 1.0
    g.fire("base_module_uninstalled", float(GYM), 4.0, 2.0)
    g.step(31)
    inst = dict(HUB7)
    del inst[4]
    assert gdiff(g, oracle(FULL, inst, {MEDICAL: 1})) == []
    assert "mr_slot_4" not in g.rows()
    quiet(g)


def t_uninstall_and_reinstall():
    g = setup(E={MEDICAL: 2})
    g.uninstall(1)
    g.step(1)
    inst = dict(HUB7)
    del inst[1]
    assert gdiff(g, oracle(FULL, inst, {})) == []
    g.step(31)
    assert "mr_slot_1" not in g.rows()
    g.install(MEDICAL, 1)
    g.step(1)
    assert gdiff(g, oracle(FULL, HUB7, {MEDICAL: 2})) == []
    quiet(g)


def t_scavenger_rarity_applied_and_restored():
    g = setup(E={SCAVENGER: 1}, chest_reload=True)
    f = 1 + 0.25 * S(1)
    want = {k: min(100, v * f) for k, v in zslv.SCAV_VANILLA.items()}
    c = g.G["chest_data"]["base_scav"]
    assert all(close(c[k], want[k]) for k in want), c
    for _ in range(3):            # each hub entry reloads vanilla; the factor is not stacked
        g.raid()
        g.back_to_hub()
        g.step(3)
        c = g.G["chest_data"]["base_scav"]
        assert all(close(c[k], want[k]) for k in want), c
    buy(g, SCAVENGER)
    f2 = 1 + 0.25 * S(2)
    assert all(close(c2, min(100, zslv.SCAV_VANILLA[k] * f2)) for k, c2 in g.G["chest_data"]["base_scav"].items())
    g.uninstall(5)
    g.step(2)
    assert g.G["chest_data"]["base_scav"] == zslv.SCAV_VANILLA
    assert g.G["chest_data"]["base_material_2"]["chance_uncommon"] == 50
    quiet(g)


def t_scavenger_no_reload_no_stacking():
    g = setup(E={SCAVENGER: 3}, chest_reload=False)
    for _ in range(4):
        g.raid()
        g.back_to_hub()
    f = 1 + 0.25 * S(3)
    c = g.G["chest_data"]["base_scav"]
    assert all(close(c[k], min(100, v * f)) for k, v in zslv.SCAV_VANILLA.items()), c
    quiet(g)


def t_saves_are_separate():
    g = setup(E={GYM: 4})
    g.save()
    g.new_game("b", levels=FULL, installed=HUB7, items=RICH, pages=12)
    g.step(20)
    assert gdiff(g, oracle(FULL, HUB7, {})) == []
    g.to_menu()
    g.load("a")
    g.step(3)
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 4})) == []
    quiet(g)


def t_raid_keeps_bonuses_without_rows():
    g = setup(E={MEDICAL: 2, GYM: 1})
    g.raid(frames=50)
    assert g.rows() == {}
    assert gdiff(g, oracle(FULL, HUB7, {MEDICAL: 2, GYM: 1})) == []
    g.back_to_hub()
    g.step(31)
    assert len(g.rows()) == 7
    quiet(g)


def t_mod_refresh_mid_hub():
    g = setup(E={GYM: 2})
    g.reload_mods()
    g.step(31)
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2})) == []
    assert len(g.rows()) == 7
    quiet(g)


def t_missing_game_function_switches_off():
    for fn in ("crafting_material_count", "base_get_occupied", "base_component_to_name"):
        g = setup(E={GYM: 2}, missing_fns=(fn,))
        g.step(31)
        assert g.mod("ml_state") == "stopped", fn
        assert any(fn in line for line in g.logs), (fn, g.logs)
        assert gdiff(g, oracle(FULL, HUB7, {})) == []
        assert g.rows() == {}
        assert g.code_failures == []


def t_no_gml_interface_switches_off():
    g = setup(E={GYM: 2}, no_bridge=True)
    g.step(10)
    assert g.mod("ml_state") == "stopped"
    assert gdiff(g, oracle(FULL, HUB7, {})) == []
    assert g.code_failures == []


def t_functions_through_asset_index():
    g = setup(E={GYM: 1}, fns_in_globals=False)
    buy(g, GYM)
    assert g.files["plus_6"] == 2
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2})) == []
    quiet(g)


def t_optional_functions_missing():
    g = setup(missing_fns=("scr_draw_text_with_box", "base_module_get_name"))
    buy(g, BED)
    assert g.files["plus_3"] == 1
    assert g.toasts == []
    assert any("Bed reinforced to +1" in t for t in g.debug), g.debug
    assert g.rows()["mr_slot_2"] == "Reinforce Bed to +2"
    quiet(g)


def t_game_changed_max_level_leaves_module_alone():
    mx = list(VANILLA_MAX)
    mx[GYM] = 3
    levels = dict(FULL)
    levels[GYM] = 3
    g = setup(E={GYM: 2, MEDICAL: 1}, levels=levels, base_lvl_max=mx)
    g.step(31)
    assert "mr_slot_4" not in g.rows()
    assert "mr_slot_1" in g.rows()
    want = oracle(levels, HUB7, {MEDICAL: 1})
    assert gdiff(g, want) == []
    quiet(g)


def t_missing_recipe_hides_that_module():
    g = setup(no_recipes=(GYM,))
    g.step(62)
    assert "mr_slot_4" not in g.rows()
    assert len(g.rows()) == 6
    n = sum("no top upgrade recipe" in line for line in g.logs)
    g.step(300)
    assert n >= 1 and sum("no top upgrade recipe" in line for line in g.logs) == n, g.logs  # once per room
    quiet(g)


def t_short_payment_grants_nothing_and_gives_back():
    g = setup(E={MEDICAL: 1}, short_removal=True, pages=12)
    before = dict(g.items)
    buy(g, STORAGE)
    assert g.items == before and g.floor == {}                   # what came out went back
    assert "plus_2" not in g.files
    assert g.G["storage_slot_unlocked"] == 12
    assert any("NOT bought" in line for line in g.logs), g.logs
    assert "was not bought" in g.toasts[-1]
    g.short_removal = False                                      # whatever was in the way is gone
    buy(g, STORAGE)                                              # the row is still there, and it buys
    assert g.files["plus_2"] == 1 and g.G["storage_slot_unlocked"] == 13
    assert gdiff(g, oracle(FULL, HUB7, {MEDICAL: 1})) == []
    quiet(g)


def in_cases(g, m, nxt, loose=0):
    """Module m's materials for +nxt sit in storage cases, `loose` of each in the stash."""
    need = cost(m, nxt)
    g.items = {item: min(loose, q) for item, q in need}
    g.cased = {item: q - min(loose, q) for item, q in need}
    return need


def t_materials_in_storage_cases_pay():
    for hook in ("recipe", "remove"):
        for loose in (0, 1):
            g = setup(case_hook=hook)
            need = in_cases(g, GYM, 1, loose)
            buy(g, GYM)
            assert g.files.get("plus_%d" % GYM) == 1, (hook, loose, g.logs)
            for item, _q in need:                                # paid exactly once
                assert g.items[item] == 0 and g.cased[item] == 0, (hook, loose, item)
            quiet(g)


def t_storage_cases_with_more_than_needed_pay_the_price_once():
    for hook in ("recipe", "remove"):
        g = setup(case_hook=hook)
        need = cost(GYM, 1)
        g.items = {item: 1 for item, _q in need}
        g.cased = {item: q + 5 for item, q in need}
        buy(g, GYM)
        assert g.files.get("plus_%d" % GYM) == 1, g.logs
        for item, _q in need:
            assert g.items[item] + g.cased[item] == 6, (hook, item, g.items[item], g.cased[item])
        quiet(g)


def t_loose_materials_never_use_the_recipe_call():
    g = setup(case_hook="recipe")
    buy(g, GYM)
    assert g.files["plus_%d" % GYM] == 1 and g.recipe_calls == []
    quiet(g)


def t_storage_cases_out_of_reach_lose_nothing():
    out_of_reach(False)


def t_failed_payment_with_a_rebate_gains_nothing():
    out_of_reach(True)


def out_of_reach(rebate):
    g = setup(case_hook="callers")
    need = in_cases(g, GYM, 1)
    last = need[-1][0]
    for item, q in need[:-1]:                                    # all loose but the last material
        g.items[item], g.cased[item] = q, 0
    g.items[last], g.cased[last] = 1, g.cased[last] - 1
    items, cased = dict(g.items), dict(g.cased)
    g.rebate = rebate
    for _ in range(3):                                           # again and again: still nothing lost
        buy(g, GYM)
        assert g.items == items and g.cased == cased and g.floor == {}
        assert "plus_%d" % GYM not in g.files
        assert "bag or stash" in g.toasts[-1], g.toasts[-1]
    g.rebate = False
    g.items[last], g.cased[last] = need[-1][1], 0                # moved to the stash, as the toast says
    buy(g, GYM)
    assert g.files["plus_%d" % GYM] == 1
    quiet(g)


def t_give_back_with_a_full_bag_stops_buying_until_the_next_load():
    g = setup(case_hook="callers", bag_room=0)
    need = in_cases(g, GYM, 1)
    first = need[0][0]
    g.items[first], g.cased[first] = 1, need[0][1] - 1
    buy(g, GYM)
    assert g.floor == {first: 1} and "plus_%d" % GYM not in g.files
    assert "BEFORE you leave" in g.toasts[-1], g.toasts[-1]
    g.step(31)
    assert g.rows() == {}                                        # not once more with a full bag
    g.save()
    g.load("a")                                                  # loading the save is enough
    g.step(31)
    assert "mr_slot_%d" % slot_of(g, GYM) in g.rows()
    quiet(g)


def t_failure_after_a_paid_material_gives_back_what_came_out():
    for rebate in (False, True):
        g = setup(case_hook="recipe")
        need = in_cases(g, GYM, 1, 2)
        g.stuck = {need[-1][0]}
        g.rebate = rebate                                        # another mod hands one back per removal
        g.cased[need[0][0]] = 0
        g.items[need[0][0]] = need[0][1]
        for item, q in need[1:-1]:
            g.items[item], g.cased[item] = q, 0
        g.items[need[-1][0]] = need[-1][1]                       # looks loose: paid after the others
        g.items[need[-1][0]] -= 1
        g.cased[need[-1][0]] = 1
        g.env.globals["StashGetPage"] = lambda env, p: []        # order unknown: the price's own order
        total = {i: g.items[i] + g.cased[i] for i, _q in need}
        for _ in range(3):
            buy(g, GYM)
            assert "plus_%d" % GYM not in g.files
            assert {i: g.items[i] + g.cased[i] for i, _q in need} == total, (rebate, g.items, total)
        quiet(g)


def t_loose_materials_are_not_touched_when_a_cased_one_fails():
    g = setup(case_hook="callers", bag_room=0)
    need = in_cases(g, GYM, 1)
    for item, q in need[:-1]:                                    # all loose but the last, which is all cased
        g.items[item], g.cased[item] = q, 0
    items = dict(g.items)
    buy(g, GYM)
    assert g.items == items and g.floor == {}, (g.items, g.floor)
    assert g.mod("ml_buy_off") is False
    quiet(g)


def t_give_back_onto_a_quick_slot_counts():
    g = setup(case_hook="callers")
    need = in_cases(g, GYM, 1, 1)
    first = need[0][0]
    g.gear = {first: 1}
    g.quick_room = {first: 1}
    buy(g, GYM)
    assert g.gear[first] == 2 and g.floor == {} and g.mod("ml_buy_off") is False, g.toasts[-1]
    quiet(g)


def t_older_functions_missing_still_buys_and_fails_safely():
    g = setup(missing_fns=("crafting_remove_raw_materials", "inventory_add_item"))
    buy(g, GYM)
    assert g.files["plus_%d" % GYM] == 1
    g = setup(missing_fns=("crafting_remove_raw_materials", "inventory_add_item"), short_removal=True)
    buy(g, GYM)
    assert "plus_%d" % GYM not in g.files
    assert g.mod("ml_buy_off") is True and "could not be given back" in g.toasts[-1], g.toasts[-1]
    g.step(31)
    assert g.rows() == {}
    quiet(g)


def t_equipped_gear_is_not_taken():
    need = dict(cost(GYM, 1))
    first = next(iter(need))
    items = dict(RICH)
    items[first] = need[first]
    g = setup(items=items)
    g.gear = {first: 4}                                          # e.g. on a quick slot
    buy(g, GYM)
    assert g.files["plus_6"] == 1
    assert g.gear[first] == 4 and g.items[first] == 0
    quiet(g)


def t_gear_does_not_count_toward_cost():
    need = dict(cost(GYM, 1))
    first = next(iter(need))
    items = dict(RICH)
    items[first] = need[first] - 1
    g = setup(items=items)
    g.gear = {first: 10}
    k = "mr_slot_%d" % slot_of(g, GYM)
    g.press(k)
    g.press(k)
    assert "needs" in g.toasts[-1]
    assert g.gear[first] == 10 and g.items[first] == need[first] - 1
    assert "plus_6" not in g.files
    quiet(g)


def t_carry_weight_reaches_the_limit():
    g = setup(E={GYM: 2, KITCHEN: 1}, installed=ALL_IN, status=(1, 0, 1))
    g.modifiers["other_mod:pack"] = ("carry_weight", 5.0)       # another mod's modifier: counted once
    g.player["backpack_now"] = 20.0
    g.step(31)
    want = oracle(FULL, ALL_IN, {GYM: 2, KITCHEN: 1}, status=(1, 0, 1))
    van = oracle(FULL, ALL_IN, {}, status=(1, 0, 1))
    want.carry_limit += 20.0
    van.carry_limit += 20.0
    assert gdiff(g, want) == []
    assert g.player["max_weight"] > van.carry_limit + 5 + 3
    for _ in range(9):                                           # across the controller's 30-frame refresh
        g.step(7)
        assert gdiff(g, want) == []
        assert close(g.player["max_weight"], want.carry_limit + 5.0)
    g.player["backpack_now"] = 0.0
    g.uninstall(4)                                               # Gym out: only Kitchen's share stays
    g.step(31)
    inst = dict(ALL_IN)
    del inst[4]
    assert gdiff(g, oracle(FULL, inst, {KITCHEN: 1}, status=(1, 0, 1))) == []
    g.G["status_state_now"] = [1.0, 1.0, 1.0]
    g.step(31)
    assert gdiff(g, oracle(FULL, inst, {KITCHEN: 1})) == []      # no share left: the vanilla limit
    assert list(g.modifiers) == ["other_mod:pack"]               # this mod adds no modifier
    quiet(g)


def t_carry_functions_missing_leave_carry_vanilla():
    for fn in ("inventory_calculate_max_weight", "mods_api5_player_mod_sum"):
        g = setup(E={GYM: 2, MEDICAL: 1}, missing_fns=(fn,))
        g.step(61)
        want = oracle(FULL, HUB7, {GYM: 2, MEDICAL: 1})
        van = oracle(FULL, HUB7, {})
        want[1] = van[1]
        want.carry_limit = van.carry_limit
        assert gdiff(g, want) == [], fn
        assert any("carry weight vanilla" in line for line in g.logs), g.logs
        quiet(g)


def t_removal_without_an_answer_uses_the_recount():
    g = setup(removal_answers=False, pages=12)
    buy(g, STORAGE)
    assert g.files["plus_2"] == 1 and g.G["storage_slot_unlocked"] == 13
    g2 = setup(removal_answers=False, short_removal=True, pages=12)
    before = g2.G["storage_slot_unlocked"]
    buy(g2, STORAGE)
    assert "plus_2" not in g2.files and g2.G["storage_slot_unlocked"] == before
    quiet(g)


def t_item_handed_back_while_paying_still_buys():
    g = setup(rebate=True, pages=12)
    buy(g, STORAGE)
    assert g.files["plus_2"] == 1 and g.G["storage_slot_unlocked"] == 13
    g.step(31)
    assert "mr_slot_0" in g.rows()
    quiet(g)


def t_raid_player_made_before_controller():
    Es = {MEDICAL: 2, GYM: 1, RANGE: 3, KITCHEN: 1}
    g = setup(E=Es, installed=ALL_IN, status=(0, 1, 2))
    g.raid(frames=3)
    want = oracle(FULL, ALL_IN, Es, status=(0, 1, 2))
    for _ in range(40):
        g.step(1)
        assert diff(g.seen, want) == []
    g.step(31)
    assert gdiff(g, want) == []
    assert any("hold through the frame (raid)" in line for line in g.logs), g.logs
    assert len(g.helpers()) == 1
    quiet(g)


def t_raid_helper_follows_the_player():
    g = setup(E={MEDICAL: 2, GYM: 1})
    g.raid(frames=5)
    want = oracle(FULL, HUB7, {MEDICAL: 2, GYM: 1})
    for k in range(20):
        g.teleport(600 + 37 * k, 900 + 11 * k)                   # walking
        g.step(1)
        assert diff(g.seen, want) == [], k
    g.teleport(9000, 9000)                                       # a jump far away: the helper is culled
    g.step(1)
    g.step(3)
    assert diff(g.seen, want) == []
    assert g.mod("ml_helper_spawns") <= 3
    quiet(g)


def t_raid_without_helper_switches_off():
    g = setup(E={MEDICAL: 2, GYM: 1}, spawn_returns=False)
    g.step(20)
    assert g.mod("ml_state") == "on"                             # the hideout works without it
    assert any("could not be placed" in line for line in g.logs), g.logs
    g.raid(frames=15)
    assert g.mod("ml_state") == "stopped"
    assert diff(g.seen, oracle(FULL, HUB7, {})) == []
    assert g.code_failures == []


def t_order_breaking_later_in_a_room_switches_off():
    g = setup(E={GYM: 2})
    g.step(40)
    quiet(g)
    g.orders["r_hub"] = ["player", "helpers", "controller"]
    g.step(12)
    assert g.mod("ml_state") == "stopped"


def t_confirmation_does_not_pass_to_another_module():
    inst = dict(HUB7)
    g = setup(installed=inst)
    k = "mr_slot_4"
    g.press(k)                                                   # arms Gym +1
    g.uninstall(4)
    g.install(FORGE, 4)                                          # Forge, already at its top level
    g.step(31)
    assert g.rows()[k] == "Reinforce Forge to +1", g.rows()[k]
    before = dict(g.items)
    g.press(k)
    assert g.items == before                                     # only shows the Forge's cost
    assert "plus_8" not in g.files and "plus_6" not in g.files
    assert "Press again" in g.toasts[-1]
    g.press(k)
    assert g.files["plus_8"] == 1
    quiet(g)


def t_sporadic_order_misses_do_not_switch_off():
    g = setup(E={GYM: 2, MEDICAL: 1})
    for _ in range(15):                                          # one bad frame now and then
        g.orders["r_hub"] = ["player", "helpers", "controller"]
        g.step(1)
        g.orders["r_hub"] = list(zslv.HUB_ORDER)
        g.step(4)
    assert g.mod("ml_state") == "on", g.logs
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2, MEDICAL: 1})) == []
    quiet(g)


def t_stale_row_after_a_silent_swap():
    """Another mod changes the slot without the game's events: the old row must not buy anything."""
    g = setup()
    k = "mr_slot_4"
    g.press(k)                                                   # arms Gym +1
    g.G["sl_base_id"][4] = float(FORGE)                          # no event fired
    before = dict(g.items)
    g.press(k)                                                   # the row still says Gym
    assert g.items == before and "plus_6" not in g.files and "plus_8" not in g.files
    g.press(k)
    g.step(31)
    assert g.rows()[k] == "Reinforce Forge to +1"
    g.press(k)
    assert g.items == before and "plus_8" not in g.files         # Forge's cost is shown first
    assert "Press again" in g.toasts[-1]
    quiet(g)


def t_armed_row_needs_the_same_module():
    g = setup()
    k = "mr_slot_4"
    g.press(k)                                                   # arms Gym +1
    g.G["sl_base_id"][4] = float(FORGE)                          # swapped without events
    g.step(31)                                                   # the row now offers the Forge
    before = dict(g.items)
    g.press(k)
    assert g.items == before and "plus_8" not in g.files
    quiet(g)


def t_helper_spawns_are_capped():
    g = setup(E={GYM: 2}, raid_order=list(zslv.HUB_ORDER))
    g.raid(frames=2)
    g.cull_all = True                                            # every helper is culled at once
    g.step(200)
    assert len(g.helpers()) == g.mod("ml_helper_max"), len(g.helpers())
    assert g.mod("ml_state") == "on"                             # the obj_player hook still does the work
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 2})) == []
    quiet(g)


def t_registry_entry_under_other_name():
    g = setup(E={GYM: 1}, registry_key="Module Reinforcement (copy)")
    g.step(5)
    assert gdiff(g, oracle(FULL, HUB7, {GYM: 1})) == []
    quiet(g)


def t_rows_at_slots():
    g = setup(installed=ALL_IN)
    g.step(31)
    for s in range(12):
        x, y, r, label, fn = g.interact["mr_slot_%d" % s]
        sx, sy = zslv.SLOT_XY[s]
        assert (x, y, r) == (sx + 24, sy + 24, 30), (s, x, y, r)
    assert g.lang == []          # v0.2.0: the game's own "highest level" line, untouched
    quiet(g)


def t_bad_file_data_ignored():
    g = game()
    g.new_game("a", levels=FULL, installed=HUB7, items=RICH, pages=12)
    g.files.update({"plus_6": -3.0, "plus_1": 1.5, "plus_3": "x", "plus_4": True})
    g.save()
    g.load("a")
    g.step(20)
    assert gdiff(g, oracle(FULL, HUB7, {})) == []
    quiet(g)


# ---------------------------------------------------------------------------------------------
# The build screen (v0.2.0): the card and Upgrade button of a module at its top level
# ---------------------------------------------------------------------------------------------
from zslv import MOD_UI, UI_KEY, UiFatal  # noqa: E402

W_CARD = 1632.0


def ui_setup(**kw):
    kw.setdefault("mod_ui_file", True)
    return setup(**kw)


def entry(g):
    return g.ui["__fileDict"][UI_KEY]


def data(g):
    return g.ui["__dataStruct"]


def show(g, m, frames=2):
    """Open the build screen at module m's slot; it steps and draws."""
    g.open_site(slot_of(g, m))
    g.step(frames)
    return g.drawn


def click(g, frames=3):
    """The click lands in the next frame's Step; the mod buys in the Begin Step after."""
    assert g.click_upgrade(), ("no Upgrade button", g.button_drawn, g.logs[-3:])
    g.step(frames)


def have(g, item):
    return g.items.get(item, 0)


def name(g, item):
    return g.G["item_data"][item]["basic"]["name"]


def t_ui_body_is_the_mods_and_rows_go():
    g = ui_setup()
    e = entry(g)
    assert e["__absolutePath"] == MOD_UI, e
    assert e["__hash"] is None and e["__function"] is None, e
    g.step(31)
    assert g.rows() == {}, g.rows()
    assert any("reinforcements are bought on the module's card" in x for x in g.logs), g.logs
    quiet(g)


def t_ui_card_shows_have_and_need():
    need = cost(GYM, 3)
    items = dict(RICH)
    items[need[0][0]] = need[0][1] - 1          # one short
    g = ui_setup(E={GYM: 2}, items=items)
    kind, lay = show(g, GYM)
    assert kind == "mod", (kind, g.logs)
    top = VANILLA_MAX[GYM]
    assert lay["panels"][0]["title"] == "Now: Lv %d +2" % top, lay["panels"][0]
    assert lay["panels"][1]["title"] == "Next level: %d +3" % top, lay["panels"][1]
    assert lay["note"] is None and lay["width"] == W_CARD
    got = [(x["item"], x["need"], x["have"], x["ok"]) for x in lay["mats"]]
    want = [(i, float(q), float(items[i]), items[i] >= q) for i, q in need]
    assert got == want, (got, want)
    assert lay["oks"] == [x[3] for x in want]
    assert len(lay["rects"]) == len(need)
    assert lay["short"] == "Short: " + name(g, need[0][0]), lay["short"]
    # the bonus lines: Now at +2, Next at +3 (the [F] row's numbers)
    assert lay["panels"][0]["lines"] and lay["panels"][1]["lines"] != lay["panels"][0]["lines"]
    assert g.button_drawn == ("Upgrade (Lv %d +3)" % top, False), g.button_drawn
    quiet(g)


def t_ui_click_buys_once_and_card_moves_on():
    g = ui_setup(E={GYM: 1})
    before = dict(g.items)
    show(g, GYM)
    assert g.button_drawn[1] is True, g.button_drawn
    old_rev = g.site["button"]["rev"]
    assert g.click_upgrade()
    assert g.click_upgrade()                    # a second click in the same frame: one request
    g.step(3)
    assert g.files["plus_%d" % GYM] == 2.0, g.files
    for i, q in cost(GYM, 2):
        assert have(g, i) == before[i] - q, (i, have(g, i), before[i], q)
    assert g.mod("ml_E")[GYM] == 2
    kind, lay = g.drawn
    assert kind == "mod" and lay["panels"][1]["title"].endswith("+3"), lay["panels"][1]["title"]
    assert g.button_drawn[0].endswith("+3)"), g.button_drawn
    # the old card's click, late: nothing
    data(g)["mr_buy"] = old_rev
    g.step(2)
    assert g.files["plus_%d" % GYM] == 2.0
    assert any("reinforced to +2" in t for t in g.toasts), g.toasts
    quiet(g)


def t_ui_short_click_says_what_is_missing():
    items = dict(RICH)
    first = cost(GYM, 1)[0]
    items[first[0]] = first[1] - 1
    g = ui_setup(items=items)
    before = dict(g.items)
    show(g, GYM)
    assert g.button_drawn[1] is False
    click(g)
    assert g.items == before and "plus_%d" % GYM not in g.files
    want = "Gym +1 needs %s %d/%d" % (name(g, first[0]), first[1] - 1, first[1])
    assert want in g.toasts, (want, g.toasts)
    quiet(g)


def t_ui_stale_or_foreign_requests_buy_nothing():
    g = ui_setup()
    show(g, GYM)
    rev = g.site["button"]["rev"]
    data(g)["mr_buy"] = 99999.0                # no card has this revision
    g.step(2)
    assert "plus_%d" % GYM not in g.files
    # the screen closed before the mod's step
    assert g.click_upgrade()
    g.close_site()
    g.step(2)
    assert "plus_%d" % GYM not in g.files
    # a popup on top (the uninstall confirm)
    show(g, GYM)
    assert g.click_upgrade()
    g.popup = True
    g.step(2)
    assert "plus_%d" % GYM not in g.files
    g.popup = False
    # the screen moved to another slot meanwhile
    show(g, GYM)
    assert g.click_upgrade()
    data(g)["base_slot_selected"] = float(slot_of(g, KITCHEN))
    g.step(2)
    assert "plus_%d" % GYM not in g.files and "plus_%d" % KITCHEN not in g.files, g.files
    assert rev >= 1
    quiet(g)


def t_ui_below_top_level_is_vanilla():
    levels = dict(FULL)
    levels[GYM] = VANILLA_MAX[GYM] - 1
    g = ui_setup(levels=levels)
    kind, lay = show(g, GYM)
    assert kind == "vanilla" and g.button_drawn is None, (kind, g.button_drawn)
    # the game's own Upgrade takes it to the top: the card and button follow
    g.G["base_lvl"][GYM] = float(VANILLA_MAX[GYM])
    g.fire("base_module_upgraded", float(GYM), float(slot_of(g, GYM)), g.G["base_lvl"][GYM])
    g.step(2)
    assert g.drawn[0] == "mod", g.drawn[0]
    assert g.button_drawn == ("Upgrade (Lv %d +1)" % VANILLA_MAX[GYM], True), g.button_drawn
    quiet(g)


def t_ui_empty_slot_draws_nothing_of_ours():
    g = ui_setup(installed={0: STORAGE, 1: MEDICAL})
    g.open_site(4)
    g.step(20)
    assert g.site["body"] == "empty" and g.drawn is None
    assert g.mod("ml_ui_on") is True, g.logs
    quiet(g)


def t_ui_every_module_card_draws():
    E = {m: (m % 3) + 1 for m in range(1, 13)}
    g = ui_setup(installed=ALL_IN, E=E, pages=5)
    for m in range(1, 13):
        kind, lay = show(g, m)
        assert kind == "mod", (m, kind, g.logs[-3:])
        assert len(lay["panels"]) == 2 and lay["mats"], m
        # base_card_wrap_lines: one array of wrapped rows per line, as base_card_draw reads them
        assert all(isinstance(r, list) and all(isinstance(x, str) for x in r) for p in lay["panels"] for r in p["rows"])
        assert all(len(p["rows"]) == len(p["lines"]) for p in lay["panels"])
        assert lay["panels"][0]["title"].endswith("+%d" % E[m]), (m, lay["panels"][0]["title"])
        g.close_site()
        g.step(1)
    quiet(g)


def t_ui_storage_pages_and_the_cap():
    g = ui_setup(pages=13)
    kind, lay = show(g, STORAGE)
    assert kind == "mod"
    assert lay["panels"][0]["lines"] == ["Stash pages 13 of 14"], lay["panels"][0]["lines"]
    assert lay["panels"][1]["lines"] == ["Stash pages 14 of 14"], lay["panels"][1]["lines"]
    click(g)
    assert g.G["storage_slot_unlocked"] == 14.0
    assert g.drawn[0] == "vanilla" and g.button_drawn is None, (g.drawn[0], g.button_drawn)
    quiet(g)


def t_ui_card_too_tall_drops_the_short_line():
    items = {k: 0 for k in RICH}
    g = ui_setup(items=items)
    build = g.mod("ml_card_build")
    tall = g.env.call(build, float(GYM), W_CARD, 768.0)
    assert tall["mrLayout"]["short"] != "", tall["mrLayout"]["short"]
    short = g.env.call(build, float(GYM), W_CARD, 300.0)
    assert short["mrLayout"]["short"] == "" and short["mrLayout"]["short_rows"] == []
    assert short["mrLayout"]["height"] < tall["mrLayout"]["height"]
    quiet(g)


def t_ui_have_counts_follow_the_bag():
    need = cost(GYM, 1)
    items = dict(RICH)
    items[need[0][0]] = 0
    g = ui_setup(items=items)
    show(g, GYM)
    assert g.button_drawn[1] is False
    g.items[need[0][0]] = need[0][1]           # handed over by another mod meanwhile
    g.step(31)
    assert g.button_drawn[1] is True, g.button_drawn
    assert g.drawn[1]["mats"][0]["have"] == float(need[0][1])
    quiet(g)


def t_ui_enter_buys_like_the_button():
    g = ui_setup()
    show(g, GYM)
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0, (g.files, g.logs[-3:])
    assert "click" in g.sounds
    # Back has the focus: Enter is the game's
    g.ux_site["focus"] = "site back"
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0
    g.ux_site["focus"] = ""
    # Enter still down from opening the screen: the game's latch
    g.ux_site["enter_up"] = False
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0
    quiet(g)


def t_ui_storage_cases_pay_on_the_card():
    g = ui_setup(case_hook="recipe")
    in_cases(g, GYM, 1, 1)
    g.step(40)
    show(g, GYM)
    click(g, 3)
    assert g.files.get("plus_%d" % GYM) == 1, g.logs
    assert not any(g.items.values()) and not any(g.cased.values())
    quiet(g)


def t_ui_failed_payment_keeps_the_card():
    g = ui_setup(short_removal=True)
    before = dict(g.items)
    show(g, GYM)
    click(g, 3)
    assert "plus_%d" % GYM not in g.files and g.items == before
    assert g.drawn[0] != "vanilla" and g.button_drawn is not None
    g.short_removal = False
    click(g, 3)
    assert g.files.get("plus_%d" % GYM) == 1, g.logs
    quiet(g)


def t_ui_failed_payment_without_give_back_takes_cards_away():
    g = ui_setup(short_removal=True, missing_fns=("inventory_add_item",))
    show(g, GYM)
    click(g, 3)
    assert "plus_%d" % GYM not in g.files
    assert g.mod("ml_buy_off") is True
    assert g.drawn[0] == "vanilla" and g.button_drawn is None, (g.drawn[0], g.button_drawn)
    assert any("NOT bought" in x for x in g.logs), g.logs
    quiet(g)


def t_ui_other_game_version_keeps_rows():
    g = ui_setup(body_md5="0123456789abcdef0123456789abcdef")
    assert UI_KEY not in g.ui["__fileDict"]     # not even made: the game makes it on opening
    g.step(31)
    assert "mr_slot_0" in g.interact, g.rows()
    assert any("game update" in x for x in g.logs), g.logs
    kind, _ = show(g, GYM)
    assert kind == "vanilla"
    quiet(g)


def t_ui_another_mods_body_is_left_alone():
    g = ui_setup(ui_prior="C:/Mods/Other/ui/their_body.ui")
    assert entry(g)["__absolutePath"] == "C:/Mods/Other/ui/their_body.ui"
    g.step(31)
    assert "mr_slot_0" in g.interact
    assert any("another mod replaces" in x for x in g.logs), g.logs
    quiet(g)


def t_ui_another_mod_takes_it_later():
    g = ui_setup()
    entry(g)["__absolutePath"] = "C:/Mods/Other/ui/their_body.ui"
    g.raid()
    g.back_to_hub()
    g.step(31)
    assert entry(g)["__absolutePath"] == "C:/Mods/Other/ui/their_body.ui"
    assert g.mod("ml_ui_on") is False and "mr_slot_0" in g.interact
    assert any("another mod replaced" in x for x in g.logs), g.logs
    quiet(g)


def t_ui_missing_ui_function_keeps_rows():
    for fn in ("base_card_layout", "__uiGlobal", "ux_site_rect"):
        g = ui_setup(missing_fns=(fn,))
        assert UI_KEY not in g.ui["__fileDict"], fn
        g.step(31)
        assert "mr_slot_0" in g.interact, fn
        assert any(fn in x for x in g.logs), (fn, g.logs)
        quiet(g)


def t_ui_missing_enter_functions_keep_the_button():
    g = ui_setup(missing_fns=("ux_scr_key", "menu_text_width"))
    show(g, GYM)
    assert g.button_drawn is not None
    assert g.site["button"]["rect"] == zslv.SITE_RECTS["site build"]
    g.enter_key = True
    g.step(2)
    assert "plus_%d" % GYM not in g.files
    click(g)
    assert g.files["plus_%d" % GYM] == 1.0
    quiet(g)


def t_ui_button_sized_for_its_label():
    g = ui_setup()
    show(g, GYM)
    r = g.site["button"]["rect"]
    label = g.button_drawn[0]
    w = max(360, math.ceil((16 * len(label) + 56 + 12 + 64) / 4) * 4)
    assert r == [1784.0 - w, 896.0, 1784.0, 968.0], (r, w)
    quiet(g)


def t_ui_restored_when_the_mod_stops():
    g = ui_setup()
    show(g, GYM)
    g.env.call(g.mod("ml_stop"), "a test stop")
    assert entry(g)["__absolutePath"] == UI_KEY and entry(g)["__hash"] is None
    assert data(g)["mr_cards"] is None
    g.close_site()
    kind, _ = show(g, GYM)
    assert kind == "vanilla"
    assert g.code_failures == []


def t_ui_restored_on_unload_and_back_after_reload():
    g = ui_setup()
    g.fire("mod_unload")
    assert entry(g)["__absolutePath"] == UI_KEY
    g.reload_mods()
    g.step(3)
    assert entry(g)["__absolutePath"] == MOD_UI, g.logs[-3:]
    kind, _ = show(g, GYM)
    assert kind == "mod"
    quiet(g)


def t_ui_mod_gone_means_vanilla_card():
    g = ui_setup()
    show(g, GYM)
    assert g.drawn[0] == "mod"
    g.obj_scripts = {}                         # this mod's code no longer runs (and nothing restored)
    g.step(32)
    assert g.drawn[0] == "vanilla" and g.button_drawn is None, (g.drawn[0], g.button_drawn)
    assert g.click_upgrade() is False


def t_ui_body_that_does_not_run_goes_back_to_vanilla():
    g = ui_setup()
    real = g._build_body

    def blank():
        real()
        if g.site["body"] == "mod":            # a run-time error at the top of the file: nothing built
            g.site.update(body="empty", button=None)
            data(g)["mr_body"] = 0.0
    g._build_body = blank
    g.open_site(slot_of(g, GYM))
    g.step(12)
    assert g.mod("ml_ui_on") is False
    assert entry(g)["__absolutePath"] == UI_KEY
    assert any("did not run" in x for x in g.logs), g.logs
    g._build_body = real
    g.close_site()
    g.step(31)
    assert "mr_slot_0" in g.interact
    quiet(g)


def button_w(label):
    """ux_site_build_width for a label, with the mock's text widths."""
    return max(360, math.ceil((16 * len(label) + 56 + 12 + 64) / 4) * 4)


def t_ui_click_and_enter_in_one_step_buy_once():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    assert g.click_upgrade()
    g.step(1)                                  # the click lands in this frame's Step
    g.enter_key = True                         # Enter, read in the next Begin Step with the click
    g.step(1)
    g.step(3)
    assert g.files["plus_%d" % GYM] == 2.0, g.files
    assert g.mod("ml_E")[GYM] == 2
    quiet(g)


def t_ui_no_slot_lookup_before_the_screen_opens():
    # base_slot_selected is undefined until the screen first opens: "site build" would stop the game
    try:
        zslv.Game(mod_enabled=False).ux_site_rect("site build")
        raise AssertionError("the mock lets site build through without a slot")
    except zslv.UiFatal:
        pass
    g = ui_setup(installed=ALL_IN)
    assert data(g).get("base_slot_selected") is None
    cards = data(g)["mr_cards"]
    assert cards is not None and all(cards[m] is not None for m in range(1, 13)), cards
    assert all(isinstance(cards[m]["mrRect"], list) for m in range(1, 13))
    g.raid()
    g.back_to_hub()
    g.step(3)
    quiet(g)


def t_ui_file_gone_after_setup_goes_back_to_vanilla():
    g = ui_setup()
    assert entry(g)["__absolutePath"] == MOD_UI
    del g.disk[MOD_UI]                         # the mod's folder changed while the game runs
    g.raid()
    g.back_to_hub()
    g.step(3)
    assert entry(g)["__absolutePath"] == UI_KEY, entry(g)
    assert any("mr_site_built.ui is missing" in x for x in g.logs), g.logs
    kind, _ = show(g, GYM)                     # no missing file read on opening
    assert kind == "vanilla"
    g.close_site()
    g.step(31)
    assert "mr_slot_0" in g.interact
    quiet(g)


def t_ui_older_build_screen_brings_the_rows_back():
    g = ui_setup(ui_kit=False)
    show(g, GYM)
    assert g.drawn[0] == "vanilla" and g.button_drawn is None
    g.step(2)
    assert g.mod("ml_ui_on") is False
    assert entry(g)["__absolutePath"] == UI_KEY
    assert any("older base_site.ui" in x for x in g.logs), g.logs
    g.close_site()
    g.step(31)
    assert "mr_slot_%d" % slot_of(g, GYM) in g.interact, g.rows()
    quiet(g)


def t_ui_button_only_with_the_card_at_its_drawn_width():
    g = ui_setup()
    g.draw_w = W_CARD - 4                      # the screen lays the card out 4 px narrower
    g.open_site(slot_of(g, GYM))
    seen = []
    for _ in range(4):
        g.step(1)
        seen.append((g.drawn[0], g.button_drawn is not None))
        assert not (g.drawn[0] == "vanilla" and g.button_drawn is not None), seen
    assert seen[-1] == ("mod", True), seen
    assert g.drawn[1]["width"] == W_CARD - 4
    click(g)
    assert g.files["plus_%d" % GYM] == 1.0
    # the screen lays it out at another width while open: laid out again at once, not 30 frames on.
    # (One frame shows the game's card under the button: a click in it carries a revision the
    # re-layout has replaced, and buys nothing.)
    g.draw_w = W_CARD - 8
    g.step(1)
    stale = g.site["button"]["rev"]
    assert g.click_upgrade()
    g.step(3)
    assert g.files["plus_%d" % GYM] == 1.0, g.files
    assert g.drawn[0] == "mod" and g.drawn[1]["width"] == W_CARD - 8, g.drawn[0]
    assert g.button_drawn is not None and g.site["button"]["rev"] != stale
    quiet(g)


def t_ui_click_on_a_relayout_step_still_buys():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    rev = g.site["button"]["rev"]
    g.env.globals["ml_ui_next"] = g.mod("ml_tick") + 1   # the card is laid out again in the next Begin Step
    assert g.click_upgrade()
    g.step(1)
    assert g.site["button"]["rev"] == rev      # nothing on it changed: the same revision
    g.step(2)
    assert g.files["plus_%d" % GYM] == 2.0, (g.files, g.logs[-3:])
    quiet(g)


def t_ui_card_that_showed_short_does_not_buy():
    need = cost(GYM, 1)
    items = dict(RICH)
    items[need[0][0]] = 0
    g = ui_setup(items=items)
    show(g, GYM)
    card = data(g)["mr_cards"][GYM]
    assert card["mrCan"] is False
    g.items[need[0][0]] = need[0][1]           # come in while the card still says short
    data(g)["mr_buy"] = card["mrRev"]          # a click on what the card showed
    g.step(1)
    assert "plus_%d" % GYM not in g.files, g.files
    g.step(1)
    assert g.button_drawn == ("Upgrade (Lv %d +1)" % VANILLA_MAX[GYM], True), g.button_drawn
    click(g)
    assert g.files["plus_%d" % GYM] == 1.0
    quiet(g)


def t_ui_closing_drops_a_click():
    g = ui_setup()
    show(g, GYM)
    data(g)["mr_buy"] = data(g)["mr_cards"][GYM]["mrRev"]
    g.close_site()
    g.step(1)
    assert data(g)["mr_buy"] == -1
    show(g, GYM)
    g.step(2)
    assert "plus_%d" % GYM not in g.files
    quiet(g)


def t_ui_reload_with_the_screen_open_keeps_it():
    g = ui_setup()
    show(g, GYM)
    g.reload_mods()                            # the screen stays; the mod sets mr_body to 0 again
    g.step(15)
    assert g.mod("ml_ui_on") is True, g.logs[-3:]
    assert not any("did not run" in x for x in g.logs), g.logs
    assert g.drawn[0] == "mod" and g.button_drawn is not None
    quiet(g)


def t_ui_cards_laid_out_once_and_only_in_the_hideout():
    g = ui_setup()
    calls = []
    fn = g.mod("ml_fn")["base_card_layout"]   # the function the mod looked up
    real = fn.fn

    def counted(m, W, pick):
        calls.append(int(m))
        return real(m, W, pick)
    fn.fn = counted
    g.raid()
    assert calls == [], calls
    g.back_to_hub()
    g.step(3)
    tops = sorted(m for m in HUB7.values())
    assert sorted(calls) == tops, (sorted(calls), tops)
    quiet(g)


def t_ui_a_refresh_publishes_once():
    g = ui_setup(installed=ALL_IN)
    real = g.mod("ml_ui_send")
    sends = []

    def counted():
        sends.append(1)
        return g.env.call(real)
    g.env.globals["ml_ui_send"] = zslv.GmlMethod(counted, "ml_ui_send")
    g.fire("base_module_upgraded", float(GYM), float(slot_of(g, GYM)), g.G["base_lvl"][GYM])
    g.step(1)
    assert len(sends) == 1, len(sends)
    assert all(data(g)["mr_cards"][m] is not None for m in range(1, 13))
    quiet(g)


def t_ui_no_card_for_a_module_not_in_a_slot():
    g = ui_setup()                             # HUB7: no Gym... it is in; Forge is not
    cards = data(g)["mr_cards"]
    assert cards[FORGE] is None and cards[GYM] is not None
    quiet(g)


def t_ui_other_card_file_keeps_rows():
    g = ui_setup(card_md5="0123456789abcdef0123456789abcdef")
    assert UI_KEY not in g.ui["__fileDict"]
    assert any("card file" in x for x in g.logs), g.logs
    g.step(31)
    assert "mr_slot_0" in g.interact
    quiet(g)


def t_ui_button_box_follows_a_longer_label():
    g = ui_setup(E={GYM: 8})
    show(g, GYM)
    label = g.button_drawn[0]
    assert label.endswith("+9)"), label
    assert g.site["button"]["rect"] == [1784.0 - button_w(label), 896.0, 1784.0, 968.0]
    click(g)
    label = g.button_drawn[0]
    assert label.endswith("+10)"), label
    assert g.site["button"]["rect"] == [1784.0 - button_w(label), 896.0, 1784.0, 968.0], g.site["button"]
    quiet(g)


def t_ui_game_upgrade_to_top_rebuilds_the_body_and_the_box_follows():
    levels = dict(FULL)
    levels[GYM] = VANILLA_MAX[GYM] - 1
    g = ui_setup(levels=levels)
    show(g, GYM)
    # the game's Upgrade: base_build (the event, inside it), then the body is built again at once
    g.G["base_lvl"][GYM] = float(VANILLA_MAX[GYM])
    g.fire("base_module_upgraded", float(GYM), float(slot_of(g, GYM)), g.G["base_lvl"][GYM])
    g.refresh_body()
    assert g.site["button"]["rect"] == zslv.SITE_RECTS["site build"]
    g.step(2)
    label = g.button_drawn[0]
    assert g.site["button"]["rect"] == [1784.0 - button_w(label), 896.0, 1784.0, 968.0], g.site["button"]
    quiet(g)


def t_ui_enter_held_from_opening_does_not_buy():
    g = ui_setup()
    g.open_site(slot_of(g, GYM))
    for _ in range(3):
        g.enter_key = True                     # held: the latch stays down
        g.step(1)
    assert "plus_%d" % GYM not in g.files
    g.step(1)
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0
    quiet(g)


def t_ui_enter_buys_only_the_card_on_screen():
    # the first draw is the game's card (laid out for another width): Enter buys nothing
    g = ui_setup()
    g.draw_w = W_CARD - 4
    g.open_site(slot_of(g, GYM))
    g.step(1)
    assert g.drawn[0] == "vanilla" and g.button_drawn is None
    g.enter_key = True
    g.step(1)
    assert "plus_%d" % GYM not in g.files, g.files
    assert "click" not in g.sounds, g.sounds    # nothing bought: no click either
    g.step(2)
    assert g.drawn[0] == "mod"
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    # the game's own Upgrade to the top rebuilt the body: the next card is not on screen yet
    levels = dict(FULL)
    levels[GYM] = VANILLA_MAX[GYM] - 1
    g = ui_setup(levels=levels)
    show(g, GYM)
    before = dict(g.items)
    g.G["base_lvl"][GYM] = float(VANILLA_MAX[GYM])
    g.fire("base_module_upgraded", float(GYM), float(slot_of(g, GYM)), g.G["base_lvl"][GYM])
    g.refresh_body()
    g.enter_key = True
    g.step(1)
    assert "plus_%d" % GYM not in g.files and g.items == before, g.files
    g.step(1)
    assert g.drawn[0] == "mod"
    g.enter_key = True
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    quiet(g)


def t_ui_press_then_enter_then_release_buys_once():
    g = ui_setup()
    before = dict(g.items)
    show(g, GYM)
    assert g.press_upgrade()                   # the mouse goes down on Upgrade (+1)
    g.enter_key = True                         # and Enter in the same frame: it buys +1 at the next step
    g.step(2)
    assert g.files.get("plus_%d" % GYM) == 1.0
    g.release_upgrade()                        # the release, on a button that shows +2 now
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    for i, q in cost(GYM, 1):
        assert have(g, i) == before[i] - q, (i, have(g, i), before[i], q)
    # a press and release on the same offer still buys
    assert g.press_upgrade()
    g.step(1)
    g.release_upgrade()
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0, g.files
    quiet(g)


def t_ui_popup_lets_go_of_a_held_press():
    g = ui_setup()
    show(g, GYM)
    assert g.press_upgrade()
    g.step(1)
    g.popup = True                             # the uninstall confirm opens over the held button
    g.step(1)
    g.popup = False
    g.step(1)
    g.release_upgrade()
    g.step(3)
    assert "plus_%d" % GYM not in g.files, g.files
    click(g)                                   # a new click works
    assert g.files.get("plus_%d" % GYM) == 1.0
    quiet(g)


def t_ui_button_box_follows_a_new_text_width():
    g = ui_setup()
    show(g, GYM)
    label = g.button_drawn[0]
    g.mod("ml_fn")["menu_keycap_width"].fn = lambda key, font: 72.0   # the pad's keycap is wider
    g.step(31)
    w = max(360, math.ceil((16 * len(label) + 72 + 12 + 64) / 4) * 4)
    assert g.site["button"]["rect"] == [1784.0 - w, 896.0, 1784.0, 968.0], (g.site["button"]["rect"], w)
    quiet(g)


def t_ui_bonuses_unchanged_by_the_screen():
    E = {GYM: 3, KITCHEN: 2, FORGE: 1}
    a = setup(E=E)
    b = ui_setup(E=E)
    show(b, GYM)
    a.step(5)
    b.step(5)
    assert a.seen == b.seen
    a.raid()
    b.raid()
    assert a.seen == b.seen
    quiet(b)



# --- Track ---------------------------------------------------------------------------------------
def top_kit(m):
    return "kit_%s_%d" % (zslv.COMPONENT[m], VANILLA_MAX[m])


def kit_line(m, need):
    """The tooltip line for module m's reinforcement: the game's text, with the top kit's name."""
    return "Needed %d to craft: %s" % (need, zslv.kit_name(m, VANILLA_MAX[m]))


def track_click(g, frames=3):
    """A click on the Track toggle: it lands in the next frame's Step; the mod turns it in the Begin Step after."""
    assert g.click_track(), ("no Track toggle", g.toggle_drawn, g.logs[-3:])
    g.step(frames)


def mine(g, mat, m):
    """The mod's entries for module m on material mat, in the game's tracking dict."""
    return [t for t in g.G["item_tracking_dict"].get(mat, []) if t.get("item_get") == top_kit(m)]


def marked(g, m, E):
    """Module m's next reinforcement (E + 1) is marked: every material once, with its own amount, and the
    readers (marks, tooltip, Mod API) take it."""
    for mat, need in cost(m, E + 1):
        got = mine(g, mat, m)
        assert len(got) == 1, (mat, got, g.G["item_tracking_dict"].get(mat))
        t = got[0]
        assert t["track_type"] == "tracking type craft" and t["item_req"] == mat, t
        assert t["item_req_n"] == need, (mat, t["item_req_n"], need)
        assert g.is_tracked(mat)
        lines = g.tracked_lines(mat)
        if not (lines and lines[-1].startswith("... +")):      # more than 6 sources: the game shows 5
            assert kit_line(m, need) in lines, (mat, lines)
        assert {"kind": "craft", "makes": top_kit(m), "need": need} in g.item_get_tracked(mat)
    return True


def unmarked(g, m):
    for mat, _ in top_recipe(m):
        assert mine(g, mat, m) == [], (mat, g.G["item_tracking_dict"].get(mat))
    return True


def track_rect(g):
    """Where the game puts Track left of Upgrade (ux_site_rect "site track" while Upgrade shows)."""
    r = g.site["button"]["rect"][0] - 40
    return [r - (84.0 + 16.0 * len("Track")) - 8, 904.0, r, 960.0]


def t_track_toggle_sits_left_of_upgrade_and_starts_off():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    assert g.button_drawn is not None
    want = track_rect(g)
    assert g.site["track"]["rect"] == want, (g.site["track"]["rect"], want)
    assert g.toggle_drawn == (want[0] + 8, 932.0, False, "Track"), g.toggle_drawn
    assert g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    assert "track_%d" % GYM not in g.files
    quiet(g)


def t_track_marks_the_next_reinforcements_materials():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    rev = g.site["button"]["rev"]
    track_click(g)
    assert g.files.get("track_%d" % GYM) == 1, g.files
    assert g.toggle_drawn[2] is True, g.toggle_drawn
    assert marked(g, GYM, 1)
    for mat, need in cost(GYM, 2):
        assert g.tracked_lines(mat) == [kit_line(GYM, need)], g.tracked_lines(mat)
    # turning Track on is not part of the card: the Upgrade button keeps its revision, and still buys
    assert g.site["button"]["rev"] == rev, (g.site["button"]["rev"], rev)
    click(g)
    assert g.files.get("plus_%d" % GYM) == 2.0, g.files
    quiet(g)


def t_track_off_takes_the_marks_away():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 1)
    track_click(g)
    assert g.files.get("track_%d" % GYM) == 0, g.files
    assert g.toggle_drawn[2] is False, g.toggle_drawn
    assert unmarked(g, GYM)
    for mat, _ in top_recipe(GYM):
        assert not g.is_tracked(mat), mat         # no key left behind: the game marks while the key exists
    assert g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    quiet(g)


def shared_kit(m):
    """Another module's kit with a material of module m's top recipe: (kit, material)."""
    mats = set(x for x, _ in top_recipe(m))
    for m2 in range(1, 13):
        for lvl in range(VANILLA_MAX[m2]):
            if m2 == m:
                continue
            for x, _ in zslv.recipe_materials(m2, lvl):
                if x in mats:
                    return "kit_%s_%d" % (zslv.COMPONENT[m2], lvl + 1), x
    raise AssertionError("no kit shares a material with module %d's top recipe" % m)


def t_track_leaves_the_games_own_tracking_alone():
    kit, mat = shared_kit(GYM)
    g = ui_setup(E={GYM: 1})
    g.quest_tracks = {mat: [("q_find", 3)]}
    g.vanilla_track(kit, True)                     # the bench's Track on a kit that needs the same material
    before = {k: [dict(x) for x in v] for k, v in g.G["item_tracking_dict"].items()}
    assert [t.get("item_get") for t in before[mat]] == [None, kit], before[mat]
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 1)
    for k, v in before.items():                    # the game's entries are all still there, unchanged, first
        assert g.G["item_tracking_dict"][k][:len(v)] == v, (k, g.G["item_tracking_dict"][k], v)
    assert [t.get("item_get") for t in g.G["item_tracking_dict"][mat]] == [None, kit, top_kit(GYM)]
    need = dict(cost(GYM, 2))[mat]
    lines = g.tracked_lines(mat)
    assert "Needed 3 for quest: q_find" in lines and kit_line(GYM, need) in lines, lines
    assert len(lines) == 3, lines
    track_click(g)
    after = {k: [dict(x) for x in v] for k, v in g.G["item_tracking_dict"].items()}
    assert after == before, (after, before)
    quiet(g)


def t_track_comes_back_after_every_reset():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    first = g.G["item_tracking_dict"]
    g.tracking_reset()                             # a quest accepted, the bench's Track, ...
    assert g.G["item_tracking_dict"] is not first and unmarked(g, GYM)
    g.step(1)
    assert marked(g, GYM, 1)
    g.vanilla_track("kit_med_station_2", True)
    g.step(1)
    assert marked(g, GYM, 1)
    g.step(40)                                     # nothing piles up over time
    assert marked(g, GYM, 1)
    quiet(g)


def t_track_moves_on_with_each_purchase():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    click(g)
    assert g.files.get("plus_%d" % GYM) == 2.0
    g.step(1)
    assert marked(g, GYM, 2), g.G["item_tracking_dict"]
    g.enter_key = True                             # Enter buys too
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 3.0, g.files
    assert marked(g, GYM, 3)
    assert g.toggle_drawn[2] is True
    quiet(g)


def t_track_in_raids_with_nothing_reinforced():
    g = ui_setup()                                 # every module at its vanilla top, nothing reinforced
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 0)
    g.close_site()
    g.raid()                                       # the save goes, the raid loads without the hub's step
    assert g.room == "r_raid"
    assert marked(g, GYM, 0), g.G["item_tracking_dict"]
    g.tracking_reset()                             # a reset in the raid
    g.step(1)
    assert marked(g, GYM, 0)
    g.back_to_hub()
    assert marked(g, GYM, 0)
    g.save()
    g.load("a")                                    # loading resets the game's dict and prunes its kits
    g.step(1)
    assert marked(g, GYM, 0)
    quiet(g)


def t_track_is_per_save():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    g.close_site()
    g.save()
    g.new_game("b", levels=FULL, installed=HUB7, items=RICH, pages=12)
    g.step(2)
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    g.save()
    g.load("a")
    g.step(1)
    assert marked(g, GYM, 1)
    g.load("b")
    g.step(1)
    assert unmarked(g, GYM)
    quiet(g)


def t_track_flag_from_file_data_only_when_one():
    for bad in ("1", 2.0, -1.0, True, None):
        g = ui_setup(E={GYM: 1})
        g.files["track_%d" % GYM] = bad
        g.save()
        g.load("a")
        g.step(2)
        if bad is True:
            continue                               # GML true == 1
        assert unmarked(g, GYM), bad
        quiet(g)
    g = ui_setup(E={GYM: 1})
    g.files["track_%d" % GYM] = 1.0
    g.save()
    g.load("a")
    g.step(2)
    assert marked(g, GYM, 1)
    quiet(g)


def t_track_marks_go_when_the_mod_stops():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 1)
    g.env.call(g.mod("ml_stop"), "a test")
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}
    g.tracking_reset()
    g.step(3)
    assert unmarked(g, GYM)
    assert g.mod("ml_state") == "stopped"


def t_track_marks_go_on_unload_and_come_back_once_after_reload():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    g.reload_mods()
    assert unmarked(g, GYM), g.G["item_tracking_dict"]
    g.step(2)
    assert marked(g, GYM, 1)                       # once: no copy left from before the reload
    quiet(g)


def t_track_without_toggle_functions():
    g = ui_setup(E={GYM: 1}, no_toggle=True)
    show(g, GYM)
    assert g.button_drawn is not None and g.toggle_drawn is None, (g.button_drawn, g.toggle_drawn)
    assert not g.click_track()
    click(g)
    assert g.files.get("plus_%d" % GYM) == 2.0     # Upgrade works without it
    g.files["track_%d" % GYM] = 1                  # tracked before (another game version): no toggle to
    g.save()                                       # turn it off, so no marks
    g.load("a")
    g.step(2)
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    quiet(g)


def t_track_stale_or_foreign_requests_do_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    rev = g.site["button"]["rev"]
    for bad in (rev + 1000, -5, "x", None, rev + 0.5):
        data(g)["mr_track"] = bad
        g.step(2)
        assert "track_%d" % GYM not in g.files, (bad, g.files)
    # another module's card revision, while this one is on screen
    other = g.mod("ml_ui_cards")[MEDICAL]
    assert other is not None
    data(g)["mr_track"] = other["mrRev"]
    g.step(2)
    assert "track_%d" % MEDICAL not in g.files, g.files
    # a popup on top
    g.popup = True
    data(g)["mr_track"] = rev
    g.step(2)
    assert "track_%d" % GYM not in g.files
    g.popup = False
    # the screen closed
    g.close_site()
    data(g)["mr_track"] = rev
    g.step(2)
    assert "track_%d" % GYM not in g.files
    assert unmarked(g, GYM)
    quiet(g)


def t_track_press_then_the_card_moves_on_then_release_does_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True                           # the pointer on Track, held down there
    g.step(1)
    assert g.press_track()
    g.step(1)
    rev = g.site["button"]["rev"]
    mat = top_recipe(GYM)[0][0]
    g.items[mat] -= 1                              # the card's counts change meanwhile: a new revision
    g.step(35)
    assert g.site["button"]["rev"] != rev, rev
    g.release_track()
    g.step(3)
    assert "track_%d" % GYM not in g.files, g.files
    track_click(g)                                 # a new click works
    assert g.files.get("track_%d" % GYM) == 1
    quiet(g)


def t_track_and_upgrade_in_one_frame():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    assert g.click_track() and g.click_upgrade()
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0 and g.files.get("track_%d" % GYM) == 1, g.files
    assert marked(g, GYM, 2)
    quiet(g)


def t_track_storage_marks_end_at_the_page_cap():
    g = ui_setup(E={STORAGE: 1}, pages=13)
    show(g, STORAGE)
    track_click(g)
    assert marked(g, STORAGE, 1)
    click(g)
    assert g.G["storage_slot_unlocked"] == 14.0
    g.step(2)
    assert unmarked(g, STORAGE), g.G["item_tracking_dict"]
    assert g.toggle_drawn is None and g.button_drawn is None
    quiet(g)


def t_track_two_modules_and_one_untracked():
    g = ui_setup(E={GYM: 1, KITCHEN: 2})
    show(g, GYM)
    track_click(g)
    g.close_site()
    show(g, KITCHEN)
    track_click(g)
    assert marked(g, GYM, 1) and marked(g, KITCHEN, 2)
    shared = set(x for x, _ in top_recipe(GYM)) & set(x for x, _ in top_recipe(KITCHEN))
    assert shared, "the mock's recipes should share a material here"
    for mat in shared:
        assert len(g.G["item_tracking_dict"][mat]) == 2
    track_click(g)                                 # Kitchen off: Gym stays
    assert unmarked(g, KITCHEN) and marked(g, GYM, 1)
    quiet(g)


def t_track_stays_through_uninstall_like_the_games():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    g.close_site()
    slot = slot_of(g, GYM)
    g.uninstall(slot)
    g.step(2)
    assert marked(g, GYM, 1)
    g.install(GYM, slot)
    show(g, GYM)
    assert g.toggle_drawn is not None and g.toggle_drawn[2] is True, g.toggle_drawn
    quiet(g)


def t_track_below_top_level_is_the_games():
    g = ui_setup(levels={**FULL, GYM: 1})
    kind, _ = show(g, GYM)
    assert kind == "vanilla" and g.toggle_drawn is None, (kind, g.toggle_drawn)
    quiet(g)


class _Boom(dict):
    def get(self, k, d=None):
        raise zslv.GmlError("a reader stopped")


def t_track_error_switches_only_tracking_off():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    g.G["item_tracking_dict"] = _Boom()            # a new dict that fails when read
    g.step(3)
    assert any("Track switched off" in x for x in g.logs), g.logs[-3:]
    assert g.mod("ml_state") == "on" and g.mod("ml_track_ok") is False
    g.G["item_tracking_dict"] = {}
    n = len(g.code_failures)
    g.step(5)
    assert len(g.code_failures) == n and g.G["item_tracking_dict"] == {}
    click(g)                                       # purchases and bonuses go on
    assert g.files.get("plus_%d" % GYM) == 2.0


def t_track_only_the_card_on_screen():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    rev = g.site["button"]["rev"]
    data(g)["mr_drawn"] = -1.0                     # the game's card is what the screen drew last
    data(g)["mr_track"] = rev
    g.step(1)
    assert "track_%d" % GYM not in g.files, g.files
    quiet(g)


def t_track_error_takes_the_marks_away():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 1)

    def boom(env, *a):
        raise zslv.GmlError("the track code failed")
    g.env.globals["ml_track_want"] = boom
    g.env.globals["ml_track_dirty"] = True
    g.step(3)
    assert g.mod("ml_track_ok") is False and g.mod("ml_state") == "on", g.logs[-3:]
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    g.tracking_reset()
    g.step(3)
    assert unmarked(g, GYM)


def t_track_every_module():
    g = ui_setup(installed=ALL_IN)
    for m in range(1, 13):
        g.files["track_%d" % m] = 1
    g.save()
    g.load("a")
    g.step(2)
    for m in range(1, 13):
        assert marked(g, m, 0), m


def t_track_flag_below_the_top_marks_nothing():
    g = ui_setup(levels={**FULL, GYM: 1})
    g.files["track_%d" % GYM] = 1
    g.save()
    g.load("a")
    g.step(2)
    assert g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    quiet(g)


def t_track_marks_go_when_purchases_stop():
    g = ui_setup(short_removal=True, missing_fns=("inventory_add_item",))
    show(g, GYM)
    track_click(g)
    assert marked(g, GYM, 0)
    click(g, 3)                                    # the payment goes wrong: no more purchases
    assert g.mod("ml_buy_off") is True
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]


def t_track_no_marks_without_the_card():
    g = ui_setup(card_md5="0123456789abcdef0123456789abcdef")    # [F] rows: no toggle
    g.files["track_%d" % GYM] = 1
    g.save()
    g.load("a")
    g.step(2)
    assert g.mod("ml_ui_on") is False and g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    g = ui_setup(E={GYM: 1})                       # the card goes vanilla later: the marks go with it
    show(g, GYM)
    track_click(g)
    g.env.call(g.mod("ml_ui_off"), "a test")
    g.step(2)
    assert unmarked(g, GYM) and g.G["item_tracking_dict"] == {}


def t_track_enter_with_the_pointer_on_it():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True
    g.step(1)
    assert data(g)["mr_track_hover"] == g.site["button"]["rev"]
    g.enter_key = True                             # the game's Enter acts on its Track under the pointer
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    assert g.files.get("track_%d" % GYM) == 1 and marked(g, GYM, 1)
    g.enter_key = True
    g.step(3)
    assert g.files.get("track_%d" % GYM) == 0 and unmarked(g, GYM)
    g.hover_track = False                          # the pointer elsewhere: Enter is Upgrade's again
    g.step(1)
    assert data(g)["mr_track_hover"] == -1
    g.enter_key = True
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0, g.files
    quiet(g)


def t_track_enter_on_it_when_upgrade_cannot():
    g = ui_setup(E={GYM: 1}, items={})             # nothing to pay with: Upgrade is greyed
    show(g, GYM)
    assert g.button_drawn is not None and g.button_drawn[1] is False, g.button_drawn
    g.hover_track = True
    g.step(1)
    g.enter_key = True
    g.step(3)
    assert g.files.get("track_%d" % GYM) == 1, g.files
    g.hover_track = False
    g.step(1)
    g.enter_key = True
    g.step(3)
    assert g.files.get("track_%d" % GYM) == 1 and g.files.get("plus_%d" % GYM) == 1.0, g.files


def t_track_hover_ends_with_the_screen():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True
    g.step(1)
    g.close_site()
    g.step(2)
    assert data(g)["mr_track_hover"] == -1
    quiet(g)


def t_track_click_and_enter_in_one_step():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    assert g.click_track()
    g.step(2)                                      # the click lands in this frame's Step
    g.enter_key = True                             # Enter, read in the next Begin Step with the click: the click's
    g.step(3)
    assert g.files.get("track_%d" % GYM) == 1 and g.files.get("plus_%d" % GYM) == 1.0, g.files
    quiet(g)


def t_track_after_an_error_the_toggle_goes():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)

    def boom(env, *a):
        raise zslv.GmlError("the track code failed")
    g.env.globals["ml_track_want"] = boom
    g.env.globals["ml_track_dirty"] = True
    g.step(3)
    assert g.mod("ml_track_ok") is False
    assert g.toggle_drawn is None and g.button_drawn is not None, (g.toggle_drawn, g.button_drawn)
    assert not g.click_track()
    data(g)["mr_track"] = g.site["button"]["rev"]  # a request anyway: nothing
    g.step(2)
    assert g.files.get("track_%d" % GYM) == 1
    data(g)["mr_track_hover"] = g.site["button"]["rev"]   # a stale hover: Enter does nothing
    g.enter_key = True
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0 and g.files.get("track_%d" % GYM) == 1, g.files
    g.enter_key = True                             # the screen wrote it off since: Enter is Upgrade's
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0 and g.files.get("track_%d" % GYM) == 1, g.files
    g.close_site()
    g.raid()
    g.back_to_hub()
    show(g, GYM)
    assert g.toggle_drawn is None and g.button_drawn is not None
    assert g.G["item_tracking_dict"] == {}


def t_track_a_failed_save_write_switches_only_track_off():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    orig = g.env.builtins["FileDataWrite"]

    def write(env, key, value):
        if str(key).startswith("track_"):
            raise zslv.GmlError("the write failed")
        return orig(env, key, value)
    g.env.builtins["FileDataWrite"] = write
    track_click(g, 4)                              # the error in this step, Track off in the next
    assert g.mod("ml_track_ok") is False and g.mod("ml_ui_on") is True and g.mod("ml_state") == "on"
    assert any("Track switched off" in x for x in g.logs), g.logs[-3:]
    assert not any("build screen left vanilla" in x for x in g.logs), g.logs[-3:]
    assert g.toggle_drawn is None and g.button_drawn is not None
    assert g.G["item_tracking_dict"] == {}
    click(g)
    assert g.files.get("plus_%d" % GYM) == 2.0


class _Flaky(dict):
    """A tracking dict whose n-th write (set or remove) fails once; fail_on: more such n."""
    def __init__(self, *a):
        super().__init__(*a)
        self.calls, self.fail_at, self.fail_on = 0, None, set()

    def _tick(self):
        self.calls += 1
        if self.fail_at is not None and self.calls == self.fail_at:
            self.fail_at = None
            raise zslv.GmlError("a write to the tracking dict failed")
        if self.calls in self.fail_on:
            self.fail_on.discard(self.calls)
            raise zslv.GmlError("a write to the tracking dict failed")

    def __setitem__(self, k, v):
        self._tick()
        super().__setitem__(k, v)

    def pop(self, *a):
        self._tick()
        return super().pop(*a)


def t_track_error_halfway_through_adding_leaves_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    d = _Flaky()
    d.fail_at = 2                                  # the second material's array fails to go in
    g.G["item_tracking_dict"] = d
    g.step(3)
    assert g.mod("ml_track_ok") is False
    assert g.G["item_tracking_dict"] is d and dict(d) == {}, dict(d)
    g.reload_mods()                                # a reload: Track works again, each mark once
    g.step(2)
    assert marked(g, GYM, 1)


def t_track_error_halfway_through_removing_leaves_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    d = _Flaky()
    g.G["item_tracking_dict"] = d
    g.step(1)
    assert marked(g, GYM, 1)
    d.calls, d.fail_at = 0, 2                      # turning it off: the second material fails to come out
    track_click(g, 4)
    assert g.mod("ml_track_ok") is False
    assert dict(d) == {}, dict(d)


def t_track_off_stays_off_when_the_screen_comes_back():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)

    def boom(env, *a):
        raise zslv.GmlError("the track code failed")
    g.env.globals["ml_track_want"] = boom
    g.env.globals["ml_track_dirty"] = True
    g.step(3)
    assert g.mod("ml_track_ok") is False
    g.close_site()
    g.env.call(g.mod("ml_ui_off"), "a test")       # the screen goes back to the game's...
    assert g.mod("ml_ui_on") is False
    g.raid()
    g.back_to_hub()                                # ...and is this mod's again in the next room
    assert g.mod("ml_ui_on") is True
    show(g, GYM)
    assert g.button_drawn is not None and g.toggle_drawn is None, (g.button_drawn, g.toggle_drawn)


def t_track_enter_with_the_pointer_arriving_in_its_frame():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True                           # the pointer gets to Track in Enter's own frame
    g.enter_key = True
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0 and g.files.get("track_%d" % GYM) == 1, g.files
    assert g.toggle_lit is True
    g.hover_track = False                          # and leaves it in Enter's frame: neither (no purchase
    g.enter_key = True                             # the player may not have meant)
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0 and g.files.get("track_%d" % GYM) == 1, g.files
    g.enter_key = True                             # off Track: Upgrade's
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0 and g.files.get("track_%d" % GYM) == 1, g.files
    quiet(g)


def t_track_release_and_enter_in_one_frame_turn_it_once():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True
    g.step(1)
    assert g.click_track()                         # down now, up the next frame...
    g.step(1)
    g.enter_key = True                             # ...with Enter in that frame
    g.step(4)
    assert g.files.get("track_%d" % GYM) == 1 and g.files.get("plus_%d" % GYM) == 1.0, g.files
    quiet(g)


def t_track_enter_as_track_goes_off_buys_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.hover_track = True
    g.step(1)

    def boom(env, *a):
        raise zslv.GmlError("the track code failed")
    g.env.globals["ml_track_want"] = boom
    g.env.globals["ml_track_dirty"] = True
    g.step(1)                                      # the error; Track goes off at the next Begin Step...
    g.enter_key = True                             # ...when the Enter of this frame is decided
    g.step(3)
    assert g.mod("ml_track_ok") is False
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    g.enter_key = True                             # the toggle is gone: Enter is Upgrade's again
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 2.0, g.files


def t_track_enter_lives_one_step():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.enter_key = True
    g.step(1)                                      # Enter came; the screen closes before it is decided
    g.close_site()
    g.step(3)
    show(g, GYM)
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    quiet(g)


def t_track_failed_flag_read_keeps_the_save_apart():
    g = ui_setup(E={GYM: 5})
    show(g, GYM)
    track_click(g)
    g.close_site()
    g.save()
    orig = g.env.builtins["FileDataRead"]

    def read(env, key, default):
        if str(key).startswith("track_"):
            raise zslv.GmlError("the read failed")
        return orig(env, key, default)
    g.env.builtins["FileDataRead"] = read
    g.new_game("b", levels=FULL, installed=HUB7, items=RICH, pages=12)
    g.step(40)
    assert g.mod("ml_E")[GYM] == 0, g.mod("ml_E")
    assert g.G["item_tracking_dict"] == {}, g.G["item_tracking_dict"]
    # the room's setup went through: the mod runs, Track alone is off, and its toggle is gone
    assert g.mod("ml_state") == "on" and g.mod("ml_track_ok") is False and g.mod("ml_ui_on") is True
    assert g.code_failures == [] or all("read failed" in x for x in g.code_failures), g.code_failures
    assert len(g.code_failures) == 1, g.code_failures
    show(g, GYM)
    assert g.button_drawn is not None and g.toggle_drawn is None
    click(g)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files


def t_track_needs_the_width_functions():
    for gone in ("menu_keycap_width", "menu_text_width"):
        g = ui_setup(E={GYM: 1}, missing_fns=(gone,))
        g.files["track_%d" % GYM] = 1
        g.save()
        g.load("a")
        show(g, GYM)
        g.step(20)
        assert g.button_drawn is not None and g.toggle_drawn is None, (gone, g.button_drawn, g.toggle_drawn)
        assert g.G["item_tracking_dict"] == {}, (gone, g.G["item_tracking_dict"])
        quiet(g)


def t_track_enter_after_the_focus_moved_in_its_frame():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.enter_key = True
    g.step(1)                                      # Enter came...
    g.ux_site["focus"] = "site back"               # ...and the arrows took the focus in that frame
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    g.ux_site["focus"] = ""
    quiet(g)


def t_track_enter_as_a_popup_closes_buys_nothing():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    g.popup = True                                 # the uninstall confirm over the screen
    g.step(2)
    g.enter_key = True                             # N and Enter: the popup's, and it closes in this frame
    g.step(1)
    g.popup = False
    g.step(3)
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files
    quiet(g)


def t_track_pointer_arriving_with_enter_as_track_goes_off():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)

    def boom(env, *a):
        raise zslv.GmlError("the track code failed")
    g.env.globals["ml_track_want"] = boom
    g.env.globals["ml_track_dirty"] = True
    g.step(1)                                      # the error; Track goes off at the next Begin Step
    g.hover_track = True                           # the pointer gets to the toggle with Enter then
    g.enter_key = True
    g.step(4)
    assert g.mod("ml_track_ok") is False
    assert g.files.get("plus_%d" % GYM) == 1.0, g.files


def t_track_enter_on_its_way_when_cleanup_fails_too():
    g = ui_setup(E={GYM: 1})
    show(g, GYM)
    track_click(g)
    d = _Flaky()
    d.fail_on = {2, 3}                             # the second insertion fails, then the first removal
    g.G["item_tracking_dict"] = d
    g.hover_track = True                           # Enter, with the pointer arriving on Track, in that frame
    g.enter_key = True
    g.step(6)
    assert g.mod("ml_track_ok") is False
    assert g.files.get("plus_%d" % GYM) == 1.0 and g.files.get("track_%d" % GYM) == 1, g.files


# ---------------------------------------------------------------------------------------------
# Korean, Simplified and Traditional Chinese: the language is LanguageGetCurrent()'s now, chosen when a text is shown
KOREAN = ("korean", "corean")
CHINESE = "chinese_simplified"
TRADITIONAL = "chinese_traditional"
LOCALIZED = KOREAN + (CHINESE, TRADITIONAL)
HANGUL = re.compile("[\uac00-\ud7a3]")
HANZI = re.compile("[\u4e00-\u9fff]")
# characters of this mod's texts that only one of the game's two Chinese files has
SIMPLIFIED_ONLY = re.compile("[丢仓会伤几击则务劳区医厨园圃复将库废开弹强归当态数无时机杀枪满状确离组经缓脚药获袭认试请负辐边还钟锻页饥饿验]")
TRADITIONAL_ONLY = re.compile("[傷儲則務勞園場將廚廢強彈復態擊數時會機歸殺減滿無爐狀產確組經腳臥藥衰裡襲覺誌認請負輻遺還邊醫鍛鐘開離頁飢餓驗體]")
SHORT_OF = {i: 0 for i in MATERIALS}


def in_language(text, lang):
    """The text is in that language: its script, not the other one's, and no Latin word but the game's own Lv / kg."""
    own, other = (HANGUL, HANZI) if lang in KOREAN else (HANZI, HANGUL)
    latin = [w for w in re.findall("[A-Za-z]{2,}", text) if w not in ("Lv", "kg")]
    assert own.search(text) and not other.search(text) and latin == [], (lang, text)
    assert not (TRADITIONAL_ONLY if lang == CHINESE else SIMPLIFIED_ONLY).search(text), (lang, text)


def mod_texts(g):
    """What the mod wrote on the card and its buttons now."""
    kind, lay = g.drawn
    assert kind == "mod", g.drawn
    out = [g.button_drawn[0]]
    for p in lay["panels"]:
        out += [p["title"]] + p["lines"] + ["".join(r) for r in p["rows"]]
    return out + ([g.toggle_drawn[3]] if g.toggle_drawn else []) + lay["short_rows"]


def t_lang_every_card_and_notice_is_in_the_language():
    for lang in LOCALIZED:
        for E in (0, 2):
            Es = {m: E for m in range(1, 13)}
            if E:
                Es[STORAGE] = 0
            for items in (RICH, SHORT_OF):
                g = ui_setup(E=Es, installed=ALL_IN, items=items, language=lang)
                for m in range(1, 13):
                    show(g, m)
                    for text in mod_texts(g):
                        in_language(text, lang)
                    n = len(g.toasts)
                    click(g)
                    assert len(g.toasts) == n + 1, (m, g.toasts[n:])
                    in_language(g.toasts[-1], lang)
                    assert "+%d" % (Es[m] + 1) in g.toasts[-1], g.toasts[-1]
                    g.close_site()
                    g.step(2)
                quiet(g)


def t_lang_every_row_and_its_notices_are_in_the_language():
    for lang in LOCALIZED:
        g = setup(installed=ALL_IN, language=lang)
        g.step(31)
        for m in range(1, 13):
            k = "mr_slot_%d" % slot_of(g, m)
            in_language(g.rows()[k], lang)
            g.press(k)
            in_language(g.toasts[-1], lang)
            assert len(g.toasts[-1]) <= 200, g.toasts[-1]
            for item, q in cost(m, 1):
                assert "%s x%d" % (g.item_name(item), q) in g.toasts[-1], g.toasts[-1]
            g.step(31)
            in_language(g.rows()[k], lang)
            g.press(k)
            in_language(g.toasts[-1], lang)
            g.step(1)
        assert all(g.files["plus_%d" % m] == 1 for m in range(1, 13))
        quiet(g)


WORDS = {
    "ko": dict(row="체육관 +1 강화", armed="확인: 체육관 +1 강화", needs="체육관 +1 재료 부족: 고철 0/5, 덕트 테이프 0/3, 가스관 0/5",
               ask="체육관 +1: 고철 x5, 덕트 테이프 x3, 가스관 x5. 휴대 무게로 인한 피로 x0.5 -> x0.35, "
                   "지구력 +20 -> +27.5, 최대 휴대 무게 +6 kg -> +8.2 kg. 다시 누르면 강화합니다.",
               done="체육관 +1 강화 완료. 휴대 무게로 인한 피로 x0.5 -> x0.35, "
                    "지구력 +20 -> +27.5, 최대 휴대 무게 +6 kg -> +8.2 kg",
               pages="보관함 +1 강화 완료. 보관함 페이지 +1 (현재 13/14)",
               crate="상자 희귀도 x1.19", now="현재: Lv 2", nxt="다음 레벨: 2 +1", button="강화 (Lv 2 +1)", track="추적",
               lines=["휴대 무게로 인한 피로 x0.35", "지구력 +27.5", "최대 휴대 무게 +8.2 kg"],
               store=["보관함 페이지 12/14", "보관함 페이지 13/14"], short="부족: 고철, 덕트 테이프, 가스관"),
    "zh": dict(row="将健身房强化至+1", armed="确认：将健身房强化至+1", needs="健身房 +1 缺少材料：废金属 0/5、胶带 0/3、煤气管 0/5",
               ask="健身房 +1：废金属 x5、胶带 x3、煤气管 x5。负重疲劳 x0.5 -> x0.35，"
                   "耐力上限 +20 -> +27.5，负重上限 +6 kg -> +8.2 kg。再按一次即可强化。",
               done="健身房已强化至+1。负重疲劳 x0.5 -> x0.35，耐力上限 +20 -> +27.5，负重上限 +6 kg -> +8.2 kg",
               pages="仓库已强化至+1。库存页 +1（当前13/14）",
               crate="箱子稀有度 x1.19", now="当前：2级", nxt="下一级：2 +1", button="升级 (2级 +1)", track="追踪",
               lines=["负重疲劳 x0.35", "耐力上限 +27.5", "负重上限 +8.2 kg"],
               store=["库存页 12/14", "库存页 13/14"], short="缺少：废金属, 胶带, 煤气管"),
    "zht": dict(row="將健身房強化至 +1", armed="確認：將健身房強化至 +1", needs="健身房 +1 缺少材料：廢金屬 0/5、膠帶 0/3、瓦斯管 0/5",
                ask="健身房 +1：廢金屬 x5、膠帶 x3、瓦斯管 x5。負重疲勞 x0.5 -> x0.35，"
                    "最大耐力 +20 -> +27.5，最大負重 +6 kg -> +8.2 kg。再按一次即可強化。",
                done="健身房已強化至 +1。負重疲勞 x0.5 -> x0.35，最大耐力 +20 -> +27.5，最大負重 +6 kg -> +8.2 kg",
                pages="儲藏室已強化至 +1。儲藏頁面 +1（目前 13/14）",
                crate="箱子稀有度 x1.19", now="目前：Lv 2", nxt="下一級：2 +1", button="升級 (Lv 2 +1)", track="追蹤",
                lines=["負重疲勞 x0.35", "最大耐力 +27.5", "最大負重 +8.2 kg"],
                store=["儲藏頁面 12/14", "儲藏頁面 13/14"], short="缺少：廢金屬, 膠帶, 瓦斯管"),
}


def words(lang):
    return WORDS["ko" if lang in KOREAN else "zh" if lang == CHINESE else "zht"]


def t_lang_exact_texts():
    for lang in LOCALIZED:
        w = words(lang)
        g = setup(language=lang, items=SHORT_OF)
        g.step(31)
        assert g.rows()["mr_slot_4"] == w["row"], g.rows()
        g.press("mr_slot_4")
        assert g.toasts[-1] == w["needs"], g.toasts
        g = setup(language=lang)
        g.press("mr_slot_4")
        assert g.toasts[-1] == w["ask"], g.toasts
        g.step(31)
        assert g.rows()["mr_slot_4"] == w["armed"], g.rows()
        g.press("mr_slot_4")
        assert g.toasts[-1] == w["done"], g.toasts
        buy(g, STORAGE)
        assert g.toasts[-1] == w["pages"], g.toasts
        g.step(31)
        g.press("mr_slot_%d" % slot_of(g, SCAVENGER))
        assert w["crate"] in g.toasts[-1], g.toasts[-1]
        g = ui_setup(language=lang, items=SHORT_OF)
        _k, lay = show(g, GYM)
        assert [p["title"] for p in lay["panels"]] == [w["now"], w["nxt"]], lay["panels"]
        assert lay["panels"][1]["lines"] == w["lines"], lay["panels"][1]
        assert lay["short"] == w["short"], lay["short"]
        assert g.button_drawn[0] == w["button"] and g.toggle_drawn[3] == w["track"], (g.button_drawn, g.toggle_drawn)
        g.close_site()
        g.step(2)
        _k, lay = show(g, STORAGE)
        assert [p["lines"][0] for p in lay["panels"]] == w["store"], lay["panels"]
        g.close_site()
        g.step(2)
        _k, lay = show(g, SCAVENGER)
        assert lay["panels"][1]["lines"][-1] == w["crate"], lay["panels"]
        quiet(g)


def t_lang_other_languages_and_unknown_ones_are_english():
    base = {}
    for lang in ("english", "german", "japanese"):
        g = setup(language=lang)
        g.step(31)
        g.press("mr_slot_4")
        got = [g.rows()["mr_slot_4"], g.toasts[-1]]
        g.press("mr_slot_4")
        got.append(g.toasts[-1])
        g = ui_setup(language=lang)
        for m in HUB7.values():
            show(g, m)
            got += mod_texts(g)
            g.close_site()
            g.step(2)
        base.setdefault("english", got)
        assert got == base["english"], (lang, got)
    assert base["english"][0] == "Reinforce Gym to +1"
    assert "Press again to confirm." in base["english"][1]


def t_lang_every_label_has_every_language():
    g = setup()
    table = g.mod("ml_show")
    for name, lang in (("ml_show_ko", "korean"), ("ml_show_zh", CHINESE), ("ml_show_zht", TRADITIONAL)):
        other = g.mod(name)
        assert set(other) == set(table), (name, set(other) ^ set(table))
        for text in other.values():
            in_language(text, lang)
    for name, lang in (("ml_names_ko", "korean"), ("ml_names_zh", CHINESE), ("ml_names_zht", TRADITIONAL)):
        names = g.mod(name)
        assert len(names) == 13 and names[0] == "", names
        for text in names[1:]:
            in_language(text, lang)
    for lang in LOCALIZED:
        g = setup(missing_fns=("base_module_get_name",), installed=ALL_IN, language=lang)
        g.step(31)
        for text in g.rows().values():
            in_language(text, lang)


def t_lang_failed_payment_notices():
    for lang in LOCALIZED:
        g = setup(short_removal=True, language=lang)                 # given back
        buy(g, STORAGE)
        first = g.toasts[-1]
        in_language(first, lang)
        assert re.search(r"\d/\d", first), first
        assert any("NOT bought: the materials did not come out as counted (" in x and " taken)" in x for x in g.logs), g.logs
        g = setup(case_hook="callers", bag_room=0, language=lang)    # the bag is full
        need = in_cases(g, GYM, 1)
        g.items[need[0][0]], g.cased[need[0][0]] = 1, need[0][1] - 1
        buy(g, GYM)
        assert g.floor == {need[0][0]: 1}
        full = g.toasts[-1]
        in_language(full, lang)
        assert len(full) <= 200 and "%s" % g.item_name(need[0][0]) in full, full
        g = setup(missing_fns=("crafting_remove_raw_materials", "inventory_add_item"), short_removal=True,
                  language=lang)                                     # nothing to give it back with
        buy(g, GYM)
        in_language(g.toasts[-1], lang)
        assert len({first, full, g.toasts[-1]}) == 3
        quiet(g)


def t_lang_traditional_failed_payments_word_for_word():
    g = setup(short_removal=True, language=TRADITIONAL)
    buy(g, GYM)
    assert re.fullmatch(r"健身房 \+1 未能強化。請將材料移到背包或儲藏：(廢金屬|膠帶|瓦斯管)（已取出 \d+/\d+）。", g.toasts[-1]), g.toasts
    g = setup(missing_fns=("crafting_remove_raw_materials", "inventory_add_item"), short_removal=True,
              language=TRADITIONAL)
    buy(g, GYM)
    assert g.toasts[-1] == "健身房 +1 未能強化，且已取出的材料無法歸還。請查看模組日誌。", g.toasts
    g = setup(case_hook="callers", bag_room=0, language=TRADITIONAL)
    need = in_cases(g, GYM, 1)
    g.items[need[0][0]], g.cased[need[0][0]] = 1, need[0][1] - 1
    buy(g, GYM)
    assert g.toasts[-1].startswith("背包已滿：離開掩體前請先取走腳邊箱子裡的材料，否則會遺失。健身房 +1 未能強化。"), g.toasts
    quiet(g)


def t_lang_change_renames_the_rows():
    g = setup(items=RICH)
    g.step(31)
    assert g.rows()["mr_slot_4"] == "Reinforce Gym to +1"
    g.step(3)
    for lang in LOCALIZED + ("english",):
        g.set_language(lang)
        g.step(2)                                                    # at once, not at the next half second
        want = "Reinforce Gym to +1" if lang == "english" else words(lang)["row"]
        assert g.rows()["mr_slot_4"] == want, (lang, g.rows())
        assert len(g.rows()) == 7
    quiet(g)


def t_lang_change_lays_out_the_open_card_again():
    g = ui_setup()
    show(g, GYM)
    track_click(g)
    prior = "english"
    for lang in LOCALIZED + ("english",):                            # korean -> corean too: the game's own part differs
        rev = g.site["button"]["rev"]
        g.set_language(lang)
        g.step(3)
        assert g.site["button"]["rev"] != rev, (prior, lang)
        texts = mod_texts(g)
        if lang == "english":
            assert texts[0] == "Upgrade (Lv 2 +1)" and "Stamina +20" in texts, texts
        else:
            assert texts[0] == words(lang)["button"], texts
            for text in texts:
                in_language(text, lang)
        prior = lang
    assert g.files["track_%d" % GYM] == 1 and g.toggle_drawn[2] is True   # Track stays on
    rev = g.site["button"]["rev"]
    g.step(200)
    assert g.site["button"]["rev"] == rev                            # the same language: the card stays
    click(g)
    assert g.files["plus_%d" % GYM] == 1
    quiet(g)


def t_lang_change_in_a_raid_and_in_the_menu():
    g = ui_setup()
    g.raid()
    g.set_language("corean")
    g.step(3)
    g.back_to_hub()
    show(g, GYM)
    assert g.button_drawn[0] == WORDS["ko"]["button"], g.button_drawn
    g.close_site()
    g.save()
    g.to_menu()
    g.set_language("english")
    g.load("a")
    show(g, GYM)
    assert g.button_drawn[0] == "Upgrade (Lv 2 +1)", g.button_drawn
    quiet(g)
    g = game(mod_ui_file=True)                                       # before any save: nothing is set up yet
    g.set_language("corean")
    assert g.code_failures == [], g.code_failures


def t_lang_log_stays_english():
    for lang in LOCALIZED:
        g = setup(language=lang)
        buy(g, GYM)
        assert any(re.search(r" \+1 bought \(.+ x5, .+ x3, .+ x5\)$", x) for x in g.logs), g.logs


def t_lang_a_value_is_in_every_language_the_same():
    """The numbers of a card line do not depend on the language."""
    seen = {}
    for lang in ("english",) + LOCALIZED:
        g = ui_setup(E={m: 2 for m in range(1, 13) if m != STORAGE}, installed=ALL_IN, language=lang)
        for m in range(1, 13):
            show(g, m)
            nums = [re.findall(r"-?\d+(?:\.\d+)?", t) for p in g.drawn[1]["panels"] for t in p["lines"]]
            assert nums and all(nums), (lang, m)
            assert seen.setdefault(m, nums) == nums, (lang, m, nums, seen[m])
            g.close_site()
            g.step(2)


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("t_")]


def main():
    global STRICT
    failed = 0
    total = 0
    only = sys.argv[1:]
    for strict in (False, True):
        STRICT = strict
        for t in TESTS:
            if only and t.__name__ not in only:
                continue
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
