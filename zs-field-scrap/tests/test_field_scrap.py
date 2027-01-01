"""Field Scrap against the mock game (tools/fsmock.py). Every test runs twice: with `and`/`or`
short-circuiting, and with both sides always evaluated (the game's Catspeak may not short-circuit)."""

import math
import os
import random
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import fsmock  # noqa: E402
from fsmock import Game, gun, ITEMS  # noqa: E402


SCRAPPABLE = sorted(i for i, v in ITEMS.items() if v[1] != "none")
OTHER_MOD = {"enabled": True, "mod_id": "other_mod", "mod_name": "Other"}   # another mod's context


def mine(g):
    """This mod's Scrap rows: (match) for each row the game keeps under this mod's context."""
    return [m for a, m, c in g.actions if a == "Scrap" and c is g._entry()]


ALL = "Scrap with parts"


def part_amount(g, part):
    """What scrapping this part on its own gives (parts come off a gun at durability 100)."""
    return field_amount(g, loot_of(part), ITEMS[part][1])


def rows(g):
    """The item ids this mod's Scrap rows are on, as the game matches them."""
    return sorted(i for i in ITEMS if any(g.row_live(g._entry()) and g._covers(m, i) for m in mine(g)))


def loot_of(item, **kw):
    loot = {"item": item, "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0,
            "placement": "player inventory"}
    loot.update({k: float(v) if isinstance(v, int) else v for k, v in kw.items()})
    return loot


def field_amount(g, loot, kind="weapon"):
    room = g.room
    if room == "r_hub":
        g.room = "room1"
    try:
        q = g.g_scrap_get_quantity(kind, loot)
    finally:
        g.room = room
    return max(1, min(999, q))


class Base(unittest.TestCase):
    STRICT = False

    def game(self, **kw):
        g = Game(strict_and_or=self.STRICT, **kw)
        g.enter_hub()
        return g

    def raid(self, **kw):
        g = self.game(**kw)
        g.enter_raid()
        return g

    def ok(self, g):
        self.assertEqual(g.code_failures, [], g.logs[-5:])
        self.assertEqual(g.cut_notices, [])
        self.assertEqual(g.floor, [])

    def scrap(self, g, loot):
        """Pick Scrap: once."""
        g.pick(loot)

    def scrap_all(self, g, loot):
        """Pick Scrap with parts: once."""
        self.assertTrue(g.pick(loot, ALL))

    def said(self, g, text):
        return any(text in n for n in g.notices)


class FieldScrapTests(Base):
    # -- where the row is -----------------------------------------------------------------------
    def test_the_rows_are_on_every_scrappable_item_in_a_raid_and_only_the_games_in_the_hideout(self):
        g = self.game()
        ak = gun("ak74")
        self.assertEqual(g.loot_action_get_array(ak), ["Scrap"])  # the game's own, in the hideout
        self.assertEqual(rows(g), [])
        g.enter_raid()
        self.assertEqual(rows(g), SCRAPPABLE)
        for item in ("ak74", "mod_scope_pso", "vest_6b2", "canned_meat", "bandage", "ammo_545x39", "bolts"):
            want = ["Scrap", ALL] if ITEMS[item][0] == "weapon" else ["Scrap"]
            self.assertEqual(g.loot_action_get_array({"item": item, "quantity": 1.0}), want, item)
        for item in ("vodka", "key_shed", "gold_chain", "scrap_weapon"):
            self.assertEqual(g.loot_action_get_array({"item": item, "quantity": 1.0}), [], item)
        g.enter_interior()
        self.assertEqual(rows(g), SCRAPPABLE)
        g.enter_hub()
        self.assertEqual(rows(g), [])
        g.enter_raid()
        self.assertEqual(rows(g), SCRAPPABLE)        # each row once, however often the rows are added
        self.assertEqual(len(mine(g)), len(set(mine(g))))
        # whole categories where every item can be scrapped; single items where some can't
        self.assertEqual(sorted(m for m in mine(g) if m.startswith("category:")),
                         ["category:ammo", "category:armor", "category:headset", "category:injector",
                          "category:medication", "category:w_mod"])
        self.assertEqual(sorted(m for m in mine(g) if not m.startswith("category:")),
                         ["aa12", "ak74", "barrett", "bolts", "canned_meat", "gun_material", "mosin", "pm"])
        self.assertTrue(any(l.endswith("Scrap row on %d items (%d rows)" % (len(SCRAPPABLE), len(mine(g))))
                            for l in g.logs), g.logs)
        self.ok(g)

    def test_a_mod_reload_in_a_raid_brings_the_rows_back_on_the_next_tick(self):
        g = self.raid()
        g.reload_mods()
        g.step(0.5)
        self.assertEqual(rows(g), SCRAPPABLE)
        self.ok(g)

    def test_an_unreadable_item_list_adds_no_rows_and_says_so_once(self):
        g = self.game()
        g.G["item_data"] = 0.0
        g.enter_raid()
        g.step(3)
        self.assertEqual(rows(g), [])
        self.assertEqual(sum("the game's item list could not be read" in n for n in g.notices), 1)
        self.ok(g)

    def test_another_mods_scrap_row_in_the_hideout_after_leaving_is_left_to_it(self):
        g = self.raid()
        g.enter_hub()
        g.actions.append(("Scrap", "canned_meat", OTHER_MOD))   # another mod's row, in the hideout
        loot = {"item": "canned_meat", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0,
                "rotation": 0.0, "placement": "player inventory"}
        g.bag.append(loot)
        g.open_inventory()
        g.pick(loot)
        self.assertEqual(g.vanilla_popups, [])
        self.ok(g)

    def test_a_mod_loaded_in_the_hideout_adds_no_rows(self):
        g = self.game()
        g.reload_mods()
        g.step(2)
        self.assertEqual(rows(g), [])
        self.ok(g)

    # -- every scrap type -----------------------------------------------------------------------
    def scrap_one(self, g, loot, kind, where="player inventory"):
        if where == "player inventory":
            g.bag.append(loot)
            g.open_inventory()
        else:
            box = [loot]
            g.open_inventory(container=box)
        want = field_amount(g, loot, kind)
        sid = fsmock.SCRAP_ITEM[kind]
        before = g.count(sid)
        self.scrap(g, loot)
        self.assertNotIn(loot, g.bag)
        return g.count(sid) - before, want

    def test_food_meds_ammo_parts_armor_and_materials_give_the_field_amount(self):
        cases = [("canned_meat", "food", dict(quantity=4)), ("bandage", "med", dict(quantity=3)),
                 ("ammo_545x39", "ammo", dict(quantity=60)), ("ammo_762x54R", "ammo", dict(quantity=7)),
                 ("mod_scope_pso", "material", dict(durability=60)), ("vest_6b2", "armor", dict(durability=37.5)),
                 ("bolts", "material", dict(quantity=10)), ("injector_adrenaline", "med", {}),
                 ("headset_lamp1", "material", dict(durability=80)),
                 # durability does not count for food, meds and ammo (scrap_get_quantity)
                 ("canned_meat", "food", dict(quantity=2, durability=40)),
                 ("injector_adrenaline", "med", dict(durability=40)),
                 ("ammo_545x39", "ammo", dict(quantity=30, durability=40))]
        for lvl in (0, 3, 4):
            for lord in (False, True):
                for item, kind, kw in cases:
                    g = self.raid()
                    g.base_level[8] = lvl
                    if lord:
                        g.skills.add("scraplord")
                    loot = {"item": item, "quantity": float(kw.get("quantity", 1)),
                            "durability": float(kw.get("durability", 100)), "x": 0.0, "y": 0.0,
                            "rotation": 0.0, "placement": "player inventory"}
                    got, want = self.scrap_one(g, loot, kind)
                    self.assertEqual(got, want, (item, lvl, lord, g.logs[-3:]))
                    self.assertGreater(want, field_amount(g, loot, kind) - 1)
                    self.assertFalse(self.said(g, "field amount"), (item, g.notices))
                    self.ok(g)

    def test_a_stack_is_scrapped_whole_and_the_notice_says_how_many(self):
        g = self.raid()
        loot = {"item": "canned_meat", "quantity": 4.0, "durability": 100.0, "x": 0.0, "y": 0.0,
                "rotation": 0.0, "placement": "player inventory"}
        g.bag.append(loot)
        g.open_inventory()
        want = field_amount(g, loot, "food")
        g.pick(loot)
        self.assertEqual(g.count("canned_meat"), 0)
        self.assertTrue(self.said(g, "Scrapped 4 Name of canned_meat: +%d Name of scrap_food." % want), g.notices)
        self.ok(g)

    def test_a_part_gives_no_parts_back(self):
        g = self.raid()
        loot = {"item": "mod_scope_pso", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0,
                "rotation": 0.0, "placement": "player inventory", "mods": {"scope": "mod_scope_pso"},
                "ammo_id": "ammo_545x39", "ammo_quantity": 30.0}
        got, want = self.scrap_one(g, loot, "material")
        self.assertEqual(got, want)
        self.assertEqual(g.count("mod_scope_pso"), 0)
        self.assertEqual(g.count("ammo_545x39"), 0)
        self.ok(g)

    def test_food_in_a_crate_for_the_host_and_not_for_a_guest(self):
        g = self.raid()
        g.coop_active = True
        g.coop_host = False
        loot = {"item": "canned_meat", "quantity": 2.0, "durability": 100.0, "x": 0.0, "y": 0.0,
                "rotation": 0.0, "placement": "other inventory"}
        box = [loot]
        g.open_inventory(container=box)
        self.scrap(g, loot)
        self.assertEqual(box, [loot])
        self.assertTrue(self.said(g, "only the host scraps items in containers"), g.notices)
        g.coop_host = True
        self.scrap(g, loot)
        self.assertEqual(box, [])
        self.assertEqual(g.count("scrap_food"), field_amount(g, loot, "food"))
        self.ok(g)

    def test_another_mods_scrap_row_on_an_item_without_this_mods_row_is_ignored(self):
        g = self.raid()
        g.actions.append(("Scrap", "vodka", OTHER_MOD))      # another mod's row
        v = {"item": "vodka", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0,
             "placement": "player inventory"}
        g.bag.append(v)
        g.open_inventory()
        n = len(g.notices)
        self.scrap(g, v)
        self.assertIn(v, g.bag)
        self.assertEqual(len(g.notices), n)
        self.ok(g)

    # -- v0.3.0 review: the confirm, worn gear, rows, the clock ------------------------------------
    def test_a_failure_removing_the_rows_still_resets_the_raid_state(self):
        g = self.raid()
        loot = loot_of("canned_meat")
        g.bag.append(loot)
        g.open_inventory()
        real = g.env.globals["ItemActionRemove"] if "ItemActionRemove" in g.env.globals else None

        def boom(env, a, match="*"):
            raise fsmock.GmlError("ItemActionRemove failed")
        g.env.builtins["ItemActionRemove"] = boom
        g.timers = {}
        g.close_inventory()
        g.enter_hub()
        self.assertTrue(any("enter_hub" in f for f in g.code_failures), g.code_failures)
        self.assertTrue(g.timers)                  # the clock runs again
        self.assertIsNone(real)

    def test_a_guest_scraps_worn_armor_and_headset_and_quick_slot_meds(self):
        for host in (True, False):
            for slot, item, kind in (("armor slot", "vest_6b2", "armor"), ("headset slot", "headset_lamp1", "material"),
                                     ("quick slot 2", "injector_adrenaline", "med"), ("quick slot 5", "bandage", "med")):
                g = self.raid()
                g.coop_active = True
                g.coop_host = host
                loot = loot_of(item, placement=slot)
                g.slots[slot] = loot
                g.open_inventory()
                want = field_amount(g, loot, kind)
                self.scrap(g, loot)
                self.assertIsNone(g.slots[slot], (host, slot, g.notices[-2:]))
                self.assertEqual(g.count(fsmock.SCRAP_ITEM[kind]), want, (host, slot))
                self.ok(g)

    def test_every_row_is_this_mods_own_after_entering_and_after_a_reload(self):
        g = self.raid()
        self.assertTrue(mine(g))
        self.assertTrue(all(c is g._entry() for a, m, c in g.actions if a == "Scrap"))
        g.reload_mods()
        g.step(0.5)
        self.assertEqual(rows(g), SCRAPPABLE)
        self.assertTrue(all(c is g._entry() for a, m, c in g.actions if a == "Scrap"))
        self.ok(g)

    def test_the_rows_cost_far_less_than_one_per_item(self):
        g = self.game()
        scans = g.action_scans
        g.enter_raid()
        added = g.action_scans - scans
        n = len(mine(g)) + sum(a == ALL for a, _m, _c in g.actions)
        self.assertLess(n, len(SCRAPPABLE))
        self.assertEqual(added, n * (n - 1) // 2)  # the game's ItemActionAdd looks through every row
        g.enter_hub()
        self.assertEqual(mine(g), [])
        self.assertEqual(g.actions, [])            # the gun row went too
        self.ok(g)

    # -- Scrap with parts -----------------------------------------------------------------------
    def test_scrap_with_parts_gives_scrap_for_the_gun_and_each_part_and_the_rounds_back(self):
        for lvl in (3, 4):
            for lord in (False, True):
                g = self.raid()
                g.base_level[8] = lvl
                if lord:
                    g.skills.add("scraplord")
                ak = gun("ak74", durability=60, ammo_q=30,
                         mods={"scope": "mod_scope_pso", "magazine": "mod_mag_ak_30"})
                g.bag.append(ak)
                g.open_inventory()
                want = field_amount(g, ak)
                parts = part_amount(g, "mod_scope_pso") + part_amount(g, "mod_mag_ak_30")
                self.scrap_all(g, ak)
                self.assertNotIn(ak, g.bag)
                self.assertEqual(g.count("scrap_weapon"), want)
                self.assertEqual(g.count("scrap_material"), parts, (lvl, lord))
                self.assertEqual(g.count("mod_scope_pso") + g.count("mod_mag_ak_30"), 0)
                self.assertEqual(g.count("ammo_545x39"), 30)
                self.assertTrue(self.said(g, "Scrapped Name of ak74 and its 2 parts: +"
                                          "%d Name of scrap_weapon and %d Name of scrap_material, and its 30 rounds back."
                                          % (want, parts)), g.notices)
                self.ok(g)

    def test_scrap_with_parts_equals_scrapping_the_gun_then_each_part(self):
        got = []
        for both in (False, True):
            g = self.raid()
            ak = gun("ak74", mods={"scope": "mod_scope_pso", "stock": "mod_mosin_stock_1"})
            g.bag.append(ak)
            g.open_inventory()
            if both:
                self.scrap_all(g, ak)
            else:
                self.scrap(g, ak)
                for l in [l for l in g.bag if ITEMS[l["item"]][0] == "w_mod"]:
                    self.scrap(g, l)
            got.append((g.count("scrap_weapon"), g.count("scrap_material")))
            self.ok(g)
        self.assertEqual(got[0], got[1])

    def test_plain_scrap_still_gives_the_parts_back(self):
        g = self.raid()
        ak = gun("ak74", mods={"scope": "mod_scope_pso"})
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertEqual(g.count("mod_scope_pso"), 1)
        self.assertEqual(g.count("scrap_material"), 0)
        self.ok(g)

    def test_scrap_with_parts_on_a_gun_that_gives_material_adds_up(self):
        g = self.raid()
        m = gun("gun_material", mods={"scope": "mod_scope_pso"})
        g.bag.append(m)
        g.open_inventory()
        want = field_amount(g, m, "material") + part_amount(g, "mod_scope_pso")
        self.scrap_all(g, m)
        self.assertEqual(g.count("scrap_material"), want)
        self.assertTrue(self.said(g, ": +%d Name of scrap_material." % want), g.notices)
        self.ok(g)

    def test_a_part_that_cant_be_scrapped_or_is_protected_comes_back(self):
        g = self.raid()
        ITEMS["mod_relic"] = ("w_mod", "none", 500, (1, 1), 1, 0.1)
        g.G["item_data"]["mod_relic"] = {"basic": {"category": "w_mod", "scrap": "none", "value": 500.0, "weight": 0.1}}
        try:
            ak = gun("ak74", mods={"scope": "mod_scope_pso", "grip": "mod_relic", "magazine": "mod_mag_ak_30"},
                     parts_data={"scope": {"fs_scrap_protected": True}})
            g.bag.append(ak)
            g.open_inventory()
            self.scrap_all(g, ak)
            self.assertEqual((g.count("mod_scope_pso"), g.count("mod_relic"), g.count("mod_mag_ak_30")), (1, 1, 0))
            self.assertEqual(g.count("scrap_material"), part_amount(g, "mod_mag_ak_30"))
            self.assertTrue(self.said(g, "and its 1 part: +"), g.notices)
            self.ok(g)
        finally:
            del ITEMS["mod_relic"]

    def test_scrap_with_parts_without_room_for_either_scrap_keeps_the_gun(self):
        for full in ("scrap_weapon", "scrap_material"):
            g = self.raid()
            ak = gun("ak74", mods={"scope": "mod_scope_pso"}, placement="other inventory")
            box = [ak]
            g.open_inventory(container=box)
            real = g.space_for
            g.space_for = lambda i, q: False if i == full else real(i, q)
            self.scrap_all(g, ak)
            self.assertEqual(box, [ak], full)
            self.assertEqual(g.bag, [])
            self.assertTrue(self.said(g, "Not enough room in your bag"), g.notices)
            self.ok(g)

    def test_scrap_with_parts_that_only_fits_in_part_is_owed(self):
        g = self.raid()
        g.bag_cells = 2
        ak = gun("ak74", mods={"scope": "mod_scope_pso"}, placement="other inventory")
        g.open_inventory(container=[ak])
        want = part_amount(g, "mod_scope_pso")
        self.assertGreater(field_amount(g, ak), 50)             # two stacks: the bag is full
        self.scrap_all(g, ak)
        self.assertEqual([(e["item"], e["quantity"]) for e in g.files["owed"]], [("scrap_material", want)])
        g.close_inventory()
        g.bag_cells = 40
        g.step(2)
        self.assertEqual(g.count("scrap_material"), want)
        self.ok(g)

    def test_the_gun_row_is_back_in_the_next_raid(self):
        g = self.raid()
        g.enter_hub()
        g.enter_raid()
        self.assertEqual(g.loot_action_get_array(gun("ak74")), ["Scrap", ALL])
        self.ok(g)

    def test_another_mods_row_of_the_same_name_on_food_is_ignored(self):
        g = self.raid()
        g.actions.append((ALL, "canned_meat", OTHER_MOD))
        loot = loot_of("canned_meat")
        g.bag.append(loot)
        g.open_inventory()
        n = len(g.notices)
        self.scrap_all(g, loot)
        self.assertIn(loot, g.bag)
        self.assertEqual(len(g.notices), n)
        self.ok(g)

    def test_a_guest_scraps_with_parts_only_what_it_carries(self):
        g = self.raid()
        g.coop_active = True
        g.coop_host = False
        ak = gun("ak74", placement="other inventory")
        box = [ak]
        g.open_inventory(container=box)
        self.scrap_all(g, ak)
        self.assertEqual(box, [ak])
        self.ok(g)

    def test_a_leftover_gun_row_in_the_hideout_opens_the_games_own_popup(self):
        g = self.raid()
        g.room = "r_hub"
        ak = gun("ak74", mods={"scope": "mod_scope_pso"})
        g.bag.append(ak)
        g.open_inventory()
        g.pick(ak, ALL)
        self.assertIn(ak, g.bag)
        self.assertEqual(len(g.vanilla_popups), 1)
        self.assertEqual(g.actions, [])
        self.ok(g)

    def test_an_item_a_mod_adds_to_a_whole_category_later_is_checked_when_picked(self):
        g = self.raid()
        g.G["item_data"]["armor_paper"] = {"basic": {"category": "armor", "scrap": "none", "value": 10.0,
                                                     "weight": 0.1}}
        ITEMS["armor_paper"] = ("armor", "none", 10, (1, 1), 1, 0.1)
        try:
            loot = loot_of("armor_paper")
            g.bag.append(loot)
            g.open_inventory()
            self.scrap(g, loot)
            self.assertIn(loot, g.bag)
            self.assertTrue(self.said(g, "can't be scrapped"), g.notices)
            self.ok(g)
        finally:
            del ITEMS["armor_paper"]

    def test_a_row_added_before_a_failure_still_answers_and_the_rest_come_later(self):
        g = self.game()
        real = g.builtins
        state = {"calls": 0, "fail": True}

        def failing():
            b = real()
            add = b["ItemActionAdd"]

            def add_then_fail(env, a, match="*"):
                state["calls"] += 1
                if state["fail"] and state["calls"] >= 4:
                    raise fsmock.GmlError("ItemActionAdd failed")
                return add(env, a, match)
            b["ItemActionAdd"] = add_then_fail
            return b
        g.builtins = failing
        g.reload_mods()
        g.enter_raid()
        self.assertEqual(len(mine(g)), 3)          # each try stops at the 4th: 3 rows in the game
        covered = rows(g)
        item = covered[0]
        loot = gun(item) if ITEMS[item][0] == "weapon" else loot_of(item)
        g.bag.append(loot)
        g.open_inventory()
        g.pick(loot)
        self.assertTrue(self.said(g, "Scrapped "), g.notices)   # a row the game shows answers
        state["fail"] = False
        g.step(1)                                  # the clock adds the rest
        self.assertEqual(rows(g), SCRAPPABLE)
        self.assertEqual(sorted(g.env.globals["fs_rows"]), sorted(mine(g)))   # carried on: nothing added twice

    def test_hovering_restarts_a_stopped_clock(self):
        g = self.raid()
        g.timers = {}                              # an error on a tick ended it
        loot = loot_of("canned_meat")
        g.bag.append(loot)
        g.open_inventory()
        g.fire("inventory_item_hover", loot, "player inventory")   # only a hover, no pick
        self.assertTrue(g.timers)
        self.ok(g)

    # -- one pick -------------------------------------------------------------------------------
    def test_one_pick_scraps_a_bag_gun_for_the_games_raid_amount(self):
        g = self.raid()
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        want = field_amount(g, ak)
        self.assertEqual(want, math.ceil(30000 * 0.004 * 1.15 * 0.5))     # half the hideout amount
        self.scrap(g, ak)
        self.assertNotIn(ak, g.bag)
        self.assertEqual(g.count("scrap_weapon"), want)
        self.assertTrue(self.said(g, "Scrapped Name of ak74: +%d" % want), g.notices)
        self.assertGreater(g.weight_checks, 0)
        self.ok(g)

    def test_a_stopped_timer_is_started_again(self):
        g = self.raid()
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        g.timers.clear()  # an error ended the timer: the game removes it without a word
        g.pick(ak)
        self.assertTrue(any("timer had stopped" in l for l in g.logs), g.logs)
        self.assertEqual(len(g.timers), 1)
        self.assertNotIn(ak, g.bag)
        self.ok(g)

    # -- the amount -----------------------------------------------------------------------------
    def test_amounts_for_damage_recycling_scrap_lord_and_forge(self):
        for dur, lvl, lord in ((37.5, 3, False), (100, 4, False), (64, 3, True), (1, 4, False), (0, 3, False)):
            g = self.raid()
            g.base_level[8] = lvl
            if lord:
                g.skills.add("scraplord")
            ak = gun("aa12", durability=dur)
            g.bag.append(ak)
            g.open_inventory()
            want = field_amount(g, ak)
            self.scrap(g, ak)
            self.assertEqual(g.count("scrap_weapon"), want, (dur, lvl, lord, g.logs[-3:]))
            self.ok(g)

    def test_the_amount_is_clamped_to_999(self):
        g = self.raid()
        g.skills.add("scraplord")
        g.base_level[8] = 4
        g.G["sk_k"][68] = 2.15
        g.bag_cells = 200
        b = gun("barrett")
        g.bag.append(b)
        g.open_inventory()
        self.assertGreater(math.ceil(160000 * 0.004 * 2.15 * 1.5 * 0.75), 999)
        self.scrap(g, b)
        self.assertEqual(g.count("scrap_weapon"), 999)
        self.ok(g)

    def test_a_gun_that_gives_material_gets_the_material_amount(self):
        g = self.raid()
        m = gun("gun_material", durability=55.5)
        g.bag.append(m)
        g.open_inventory()
        g.pick(m)
        self.assertEqual(g.count("scrap_material"), field_amount(g, m, "material"))
        self.ok(g)

    def test_a_gun_that_cant_be_scrapped_has_no_row(self):
        g = self.raid()
        n = gun("gun_none")
        g.bag.append(n)
        g.open_inventory()
        self.assertFalse(g.pick(n))
        self.assertIn(n, g.bag)
        self.ok(g)

    # -- parts and rounds -------------------------------------------------------------------------
    def test_parts_and_rounds_come_back(self):
        g = self.raid()
        m = gun("mosin", mods={"stock": "mod_mosin_stock_1", "scope": "mod_scope_pso"}, ammo="ammo_762x54R", ammo_q=5)
        g.bag.append(m)
        g.open_inventory()
        g.pick(m)
        self.assertTrue(self.said(g, "and its 2 parts and 5 rounds back"), g.notices)
        self.assertEqual(g.count("mod_mosin_stock_1"), 1)
        self.assertEqual(g.count("mod_scope_pso"), 1)
        self.assertEqual(g.count("ammo_762x54R"), 5)
        self.assertEqual(g.count("scrap_weapon"), field_amount(g, m))
        self.ok(g)

    def test_many_rounds_come_back_in_stacks(self):
        g = self.raid()
        ak = gun("ak74", ammo="ammo_545x39", ammo_q=150)
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertEqual(g.count("ammo_545x39"), 150)
        self.assertTrue(all(l["quantity"] <= 60 for l in g.bag if l["item"] == "ammo_545x39"))
        self.ok(g)

    # -- rounds stay in the open container ----------------------------------------------------------
    def boxed(self, box, ammo_q=30, act="Scrap", before=None, **kw):
        g = self.raid(**kw)
        ak = gun("ak74", ammo_q=ammo_q, mods={"scope": "mod_scope_pso"}, placement="other inventory")
        box.append(ak)
        if before:
            before(g, ak)
        g.open_inventory(container=box)
        self.assertTrue(g.pick(ak, act))
        self.ok(g)
        return g

    def stacks(self, box):
        return [l["quantity"] for l in box if l["item"] == "ammo_545x39"]

    def test_rounds_stay_in_the_container(self):
        for act, scopes in (("Scrap", 1), (ALL, 0)):
            box = []
            g = self.boxed(box, act=act)
            self.assertEqual((self.stacks(box), g.count("ammo_545x39"), g.count("mod_scope_pso")), ([30], 0, scopes))
            self.assertTrue(g.notices[-1].endswith(" 30 rounds left there."), g.notices)
            g.close_inventory()
            g.step(3)
            self.assertEqual(g.count("ammo_545x39"), 0)

    def test_rounds_stack_in_the_container(self):
        box = [dict(loot_of("ammo_545x39", quantity=50), x=0.0, y=0.0), dict(loot_of("ammo_545x39", quantity=5), x=16.0, y=0.0, seen=False),
               dict(loot_of("ammo_545x39", quantity=5), x=32.0, y=0.0, mod_data={"k": 1})]
        g = self.boxed(box, ammo_q=100, before=lambda g, ak: ak.update(x=0.0, y=16.0))
        self.assertEqual(self.stacks(box), [60, 5, 5, 60, 30])
        self.assertEqual([(l["x"], l["y"]) for l in box[3:]], [(48, 0), (64, 0)])

    def test_a_gun_from_the_bag_too(self):
        g = self.raid()
        ak = gun("ak74", ammo_q=30)
        g.bag.append(ak)
        box = []
        g.open_inventory(container=box)
        self.scrap(g, ak)
        self.assertEqual((self.stacks(box), g.count("ammo_545x39")), ([30], 0))

    def test_no_room_there_the_rounds_come_along(self):
        box = [dict(loot_of("vodka"), x=float(16 * (i % 8)), y=float(16 * (i // 8))) for i in range(88)]
        g = self.boxed(box, before=lambda g, ak: ak.update(x=0.0, y=0.0))
        self.assertEqual((self.stacks(box), g.count("ammo_545x39")), ([], 30))
        self.assertIn("30 rounds back", g.notices[-1])

    def test_rounds_to_the_bag_without_a_container(self):
        for kw, setup in (({"missing_fns": ("class_ui_item",)}, None), ({"missing_fns": ("uiGetData",)}, None),
                          ({}, lambda g, ak: setattr(g, "window", 1.0))):
            box = []
            g = self.boxed(box, before=setup, **kw)
            self.assertEqual((self.stacks(box), g.count("ammo_545x39")), ([], 30))

    def test_the_bags_own_screen_is_no_container(self):
        g = self.raid()
        ak = gun("ak74", ammo_q=30)
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertEqual((g.ground, g.count("ammo_545x39")), ([], 30))
        self.assertIn("30 rounds back", g.notices[-1])
        self.ok(g)

    def test_a_pets_pack_gets_none(self):
        box = []
        g = self.boxed(box, before=lambda g, ak: setattr(g, "pet", True))
        self.assertEqual((self.stacks(box), g.count("ammo_545x39")), ([], 30))

    def test_what_waits_is_kept_when_the_screen_fails(self):
        g = self.raid()
        ak = gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso"}, placement="other inventory")
        g.bag_cells = 2

        def fail(*a):
            raise fsmock.GmlError("the screen")
        g.G["ui_convert_loot_to_element"] = fsmock.GmlMethod(fail, "ui_convert_loot_to_element")
        g.open_inventory(container=[ak])
        g.pick(ak)
        self.assertEqual([(e["item"], e["quantity"]) for e in g.files["owed"]], [("mod_scope_pso", 1)])

    def test_coop_does_not_take_them_for_a_hand_over(self):
        snap = {"items": []}
        g = self.boxed([], before=lambda g, ak: g.G.__setitem__("coop", {"open_snap": snap}))
        self.assertEqual(snap["items"], [{"item": "ammo_545x39", "quantity": 30}])

    # -- scrap all ------------------------------------------------------------------------------------
    def found(self):
        rows = [gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso"}, x=0, y=0, placement="other inventory"),
                loot_of("canned_meat", quantity=4), loot_of("vest_6b2"), loot_of("vodka"), loot_of("ammo_545x39", quantity=10)]
        for i, l in enumerate(rows[1:]):
            l.update(x=float(16 * (2 * i)), y=80.0, placement="other inventory", rotation=0.0)
        return rows

    def frames(self, g, n=1):
        for _ in range(n):
            g.fire("draw_gui")

    def click(self, g, wait=35):
        self.assertTrue(g.key_on, g.logs[-5:])
        self.frames(g, wait)                               # longer than a double click
        g.ui["fs_all_click"] = True
        self.frames(g)

    def all_raid(self, box, **kw):
        g = self.raid(**kw)
        g.step(1)
        g.bag_cells = 200
        g.open_inventory(container=box)
        self.frames(g, 2)
        return g

    def test_scrap_all(self):
        box = self.found()
        g = self.all_raid(box)
        want = {}
        for l in box:
            kind = ITEMS[l["item"]][1]
            if kind != "none":
                l2 = dict(l, quantity=40.0) if l["item"] == "ammo_545x39" else l       # with the gun's rounds
                sid = fsmock.SCRAP_ITEM[kind]
                want[sid] = want.get(sid, 0) + field_amount(g, l2, kind)
        want["scrap_material"] = want.get("scrap_material", 0) + part_amount(g, "mod_scope_pso")
        self.assertEqual(g.ui["fs_all_label"], "Scrap all")
        self.click(g)
        self.assertEqual(len(box), 5)                      # asked first
        self.frames(g)
        self.assertEqual(g.ui["fs_all_label"], "Scrap 4?")
        self.click(g)
        self.frames(g, 20)
        self.assertEqual([l["item"] for l in box], ["vodka"])
        self.assertEqual({s: g.count(s) for s in want}, want)
        self.assertEqual((g.count("ammo_545x39"), len(g.notices), g.keys_built), (0, 1, 1))
        self.assertTrue(g.notices[0].startswith("Scrapped 4 items: +"), g.notices)
        self.assertFalse(g.ui["fs_all_ready"])
        self.ok(g)

    def test_scrap_all_needs_the_second_click_in_time(self):
        box = self.found()
        g = self.all_raid(box)
        self.click(g)
        self.frames(g, 300)
        self.click(g)
        self.frames(g, 20)
        self.assertEqual((len(box), g.notices), (5, []))

    def test_scrap_all_leaves_what_is_marked(self):
        box = self.found() + [dict(loot_of("bandage"), x=0.0, y=160.0, seen=False, placement="other inventory"),
                              dict(loot_of("bolts"), x=16.0, y=160.0, fs_scrap_protected=True, placement="other inventory")]
        g = self.raid()
        g.tracked, g.quest = {"canned_meat"}, {"vest_6b2"}
        g.G["zs_qol_favorites"] = {"flags": {"ak74": True}}
        g.step(1)
        g.open_inventory(container=box)
        self.frames(g, 2)
        self.click(g)
        self.click(g)
        self.frames(g, 20)
        self.assertEqual([l["item"] for l in box], ["ak74", "canned_meat", "vest_6b2", "vodka", "bandage", "bolts"])
        self.ok(g)

    def test_scrap_all_in_a_full_bag(self):
        box = self.found()
        g = self.all_raid(box)
        g.bag_cells = 2
        self.click(g)
        self.click(g)
        self.frames(g, 30)
        self.assertEqual(len(g.notices), 1)
        self.assertIn("No room in your bag for the rest.", g.notices[0])
        self.assertGreater(len(box), 1)
        self.assertEqual(g.floor, [])
        n = len(box)
        g.bag_cells = 200                                  # room was made: again
        self.frames(g, 12)
        self.click(g)
        self.click(g)
        self.frames(g, 30)
        self.assertEqual([l["item"] for l in box], ["vodka"])

    def test_scrap_all_stops_when_the_container_closes_or_on_a_click(self):
        for how in ("close", "click", "drag"):
            box = self.found()
            g = self.all_raid(box)
            self.click(g)
            self.click(g)
            self.frames(g, 1)
            n = len(box)
            if how == "close":
                g.close_inventory()
            elif how == "click":
                self.click(g, 0)
            else:
                g.drag_on = {"loot": 1}
            self.frames(g, 20)
            self.assertEqual(len(box), n, how)

    def test_scrap_all_is_not_a_double_click(self):
        box = self.found()
        g = self.all_raid(box)
        self.click(g)
        self.click(g, 5)
        self.frames(g, 20)
        self.assertEqual((len(box), g.ui["fs_all_label"]), (5, "Scrap 4?"))

    def test_scrap_all_gives_marked_attachments_back(self):
        for how in ("tracked", "quest", "favorite"):
            box = self.found()[:1]
            g = self.all_raid(box)
            if how == "favorite":
                g.G["zs_qol_favorites"] = {"flags": {"mod_scope_pso": True}}
            else:
                setattr(g, how, {"mod_scope_pso"})
            self.click(g)
            self.click(g)
            self.frames(g, 20)
            self.assertEqual((box, g.count("mod_scope_pso")), ([], 1), how)
            self.ok(g)

    def test_what_is_revealed_after_the_question_stays(self):
        for when in ("asking", "running"):
            late = dict(loot_of("bandage"), x=0.0, y=160.0, seen=False, placement="other inventory")
            box = self.found() + [late]
            g = self.all_raid(box)
            self.click(g)
            if when == "asking":
                late["seen"] = True
            self.click(g)
            self.frames(g, 1)
            late["seen"] = True
            self.frames(g, 20)
            self.assertEqual([l["item"] for l in box], ["vodka", "bandage"], when)
            self.frames(g, 20)
            self.assertEqual(g.ui["fs_all_label"], "Scrap all")
            self.assertTrue(g.ui["fs_all_ready"])          # the next question has it

    def test_scrap_all_button_is_only_where_it_works(self):
        for how in ("bag", "pet", "window", "guest", "forge", "hub", "missing"):
            g = self.raid(**({"missing_fns": ("uiFileExecute",)} if how == "missing" else {}))
            g.pet, g.coop_active, g.coop_host = how == "pet", how == "guest", how != "guest"
            g.window = {} if how == "window" else None
            if how == "forge":
                g.base_level[8] = 2
            if how == "hub":
                g.room = "r_hub"
            g.step(1)
            g.open_inventory(container=None if how == "bag" else self.found())
            self.frames(g, 5)
            self.assertEqual(g.keys_built, 0, how)
            self.ok(g)

    def test_scrap_all_button_that_fails_is_cleaned_up(self):
        g = self.raid()
        g.step(1)
        g.broken = True
        g.open_inventory(container=self.found())
        try:
            self.frames(g, 1)
        except Exception:
            pass
        self.frames(g, 3)
        self.assertEqual((g.context, g.roots), (["base"], ["base"]))
        self.assertEqual(sum("no Scrap all button" in l for l in g.logs), 1)

    # -- room in the bag --------------------------------------------------------------------------
    def test_no_room_for_the_scrap_refuses_before_taking(self):
        g = self.raid()
        ak = gun("ak74", placement="other inventory")
        g.bag_cells = 1  # the scrap needs 2 stacks
        g.open_inventory(container=[ak])
        self.scrap(g, ak)
        self.assertEqual(g.container, [ak])
        self.assertEqual(g.count("scrap_weapon"), 0)
        self.assertTrue(self.said(g, "Not enough room in your bag for 69 Name of scrap_weapon"), g.notices)
        self.ok(g)

    def test_a_full_bag_the_items_own_cells_take_its_scrap(self):
        g = self.raid()
        ak = gun("ak74", mods={"scope": "mod_scope_pso"})
        g.bag_cells = 8                            # the gun fills the bag; its scrap needs 2 + 1 cells
        g.bag.append(ak)
        g.open_inventory()
        self.scrap_all(g, ak)
        self.assertEqual((g.count("scrap_weapon"), g.count("scrap_material")), (69, part_amount(g, "mod_scope_pso")))
        self.assertEqual(g.files.get("owed", []), [])
        self.ok(g)
        # an item whose cells are too few for its scrap is kept
        g = self.raid()
        g.skills.add("scraplord")
        many = loot_of("canned_meat", quantity=5)
        g.bag_cells = 1
        g.bag.append(many)
        g.open_inventory()
        self.assertGreater(field_amount(g, many, "food"), 20)
        self.scrap(g, many)
        self.assertEqual(g.bag, [many])
        self.ok(g)

    def scrap_stack(self, item, q, **kw):
        return dict(loot_of(item, quantity=q), **kw)

    def test_scrap_tops_up_part_filled_stacks_first(self):
        for where in ("player inventory", "quick slot 3"):
            for full, have in (((45, 10, 50), [50, 28, 50]), ((49, 49, 49), [50, 50, 50, 20])):
                if where != "player inventory" and len(have) == 4:
                    continue
                g = self.raid()
                stacks = [self.scrap_stack("scrap_material", q, placement="player inventory") for q in full]
                g.bag += stacks
                if where != "player inventory":
                    moved = g.bag.pop(0)
                    moved["placement"] = where
                    g.slots[where] = moved
                vest = gun("gun_material", placement="other inventory", durability=100)
                self.assertEqual(field_amount(g, vest, "material"), 23)
                g.open_inventory(container=[vest])
                before = sum(full)
                self.scrap(g, vest)
                got = sorted(l["quantity"] for l in stacks)
                self.assertEqual(got if where != "player inventory" else [l["quantity"] for l in stacks],
                                 [33, 45, 50] if where != "player inventory" else have[:3] if len(have) == 4 else [50, 28, 50])
                self.assertEqual(sum(l["item"] == "scrap_material" for l in g.bag), len(stacks) - (where != "player inventory") + (len(have) == 4))
                self.ok(g)

    def test_part_filled_stacks_are_room_enough_in_a_full_bag(self):
        g = self.raid()
        g.bag_cells = 2
        g.bag += [self.scrap_stack("scrap_weapon", 10), self.scrap_stack("scrap_weapon", 20)]
        ak = gun("ak74", placement="other inventory")
        g.open_inventory(container=[ak])
        self.scrap(g, ak)                          # 69 into 40 + 30
        self.assertEqual([l["quantity"] for l in g.bag], [50, 49])
        self.assertEqual(g.container, [])
        self.assertEqual(g.files.get("owed", []), [])
        self.ok(g)

    def test_returned_rounds_top_up_and_a_part_with_data_doesnt(self):
        g = self.raid()
        g.bag.append(self.scrap_stack("ammo_545x39", 40))
        g.window = 1.0
        ak = gun("ak74", ammo_q=15, placement="other inventory")
        g.open_inventory(container=[ak])
        self.scrap(g, ak)
        self.assertEqual([l["quantity"] for l in g.bag if l["item"] == "ammo_545x39"], [55])
        self.ok(g)

    def with_item(self, item, row):
        ITEMS[item] = row
        self.addCleanup(ITEMS.pop, item, None)

    def test_a_part_with_data_never_joins_another_stack(self):
        self.with_item("mod_clip", ("w_mod", "material", 500, (1, 1), 5, 0.1))      # a mod's stackable part
        for data, want in ((None, [2]), ({"mymod": 1}, [1, 1])):
            g = self.raid()
            g.bag.append(loot_of("mod_clip"))
            ak = gun("ak74", mods={"scope": "mod_clip"}, parts_data={"scope": data} if data else None,
                     placement="other inventory")
            g.open_inventory(container=[ak])
            self.scrap(g, ak)
            clips = [l for l in g.bag if l["item"] == "mod_clip"]
            self.assertEqual([l["quantity"] for l in clips], want)
            self.assertEqual(clips[-1].get("mod_data"), data)
            self.ok(g)

    def test_own_cells_must_hold_every_kind_of_scrap(self):
        self.with_item("tiny_gun", ("weapon", "weapon", 30000, (2, 1), 1, 1.0))
        g = self.raid()
        tiny = gun("tiny_gun", mods={"scope": "mod_scope_pso"})     # 2 stacks + 1, in its 2 cells
        g.bag_cells = 2
        g.bag.append(tiny)
        g.open_inventory()
        self.scrap_all(g, tiny)
        self.assertEqual(g.bag, [tiny])
        self.assertTrue(self.said(g, "Not enough room"), g.notices)
        self.ok(g)

    def test_leftovers_top_up_with_the_inventory_closed(self):
        g = self.leftover_raid(ammo_q=30)
        g.close_inventory()
        g.bag_cells = 3
        g.bag.append(self.scrap_stack("ammo_545x39", 45))
        g.step(2)
        self.assertEqual([l["quantity"] for l in g.bag if l["item"] == "ammo_545x39"], [60])
        self.assertEqual(self.owed(g), [("ammo_545x39", 15, True)])
        self.ok(g)

    def test_without_the_games_add_function_new_stacks_are_made(self):
        g = self.raid(missing_fns=("inventory_add_item",))
        g.bag.append(self.scrap_stack("scrap_weapon", 10))
        g.bag_cells = 2
        ak = gun("ak74", placement="other inventory")
        g.open_inventory(container=[ak])
        self.scrap(g, ak)
        self.assertEqual(g.container, [ak])        # 2 new stacks don't fit beside the first
        g.bag_cells = 3
        self.scrap(g, ak)
        self.assertEqual([l["quantity"] for l in g.bag], [10, 50, 19])
        self.ok(g)

    # -- the Forge gate ------------------------------------------------------------------------------
    def test_no_rows_below_forge_level_3(self):
        for lvl in (0, 1, 2):
            g = self.game()
            g.base_level[8] = lvl
            g.enter_raid()
            g.step(3)
            self.assertEqual(g.actions, [], lvl)
            for l in (gun("ak74"), loot_of("canned_meat")):
                self.assertEqual(g.loot_action_get_array(l), [], lvl)
            self.assertTrue(any("below level 3" in l for l in g.logs), g.logs)
            self.assertEqual(g.notices, [])
            g.enter_hub()
            g.base_level[8] = 3                    # upgraded in the hideout: there in the next raid
            g.enter_raid()
            self.assertEqual(g.loot_action_get_array(gun("ak74")), ["Scrap", ALL])
            g.enter_hub()
            g.base_level[8] = 2                    # and gone again when the Forge is
            g.enter_raid()
            self.assertEqual(g.actions, [])
            self.ok(g)

    def test_an_unreadable_forge_level_adds_no_rows(self):
        g = self.game()
        g.G["base_module_get_level"] = fsmock.GmlMethod(lambda m: None, "base_module_get_level")
        g.enter_raid()
        self.assertEqual(g.actions, [])
        self.ok(g)

    def test_when_the_game_refuses_the_take_nothing_is_given(self):
        g = self.raid()
        ak = gun("ak74", placement="other inventory", mods={"scope": "mod_scope_pso"})
        box = [ak]
        g.open_inventory(container=box)
        g.take_refuses = True
        self.scrap(g, ak)
        self.assertEqual(box, [ak])
        self.assertEqual(g.bag, [])
        self.assertEqual(g.files.get("owed", []), [])
        self.assertTrue(self.said(g, "can't be taken from there"), g.notices)
        self.ok(g)

    def test_space_check_lies_the_scrap_is_kept_not_lost(self):
        g = self.raid()
        g.space_lies = True
        ak = gun("ak74", placement="other inventory")
        g.bag_cells = 1
        g.open_inventory(container=[ak])
        want = field_amount(g, ak)
        self.scrap(g, ak)
        got = g.count("scrap_weapon") + sum(e["quantity"] for e in g.files.get("owed", []) if e["item"] == "scrap_weapon")
        self.assertEqual(got, want)
        self.ok(g)

    # -- leftovers ----------------------------------------------------------------------------------
    def leftover_raid(self, ammo_q=30, mods=None):
        """A raid where a crate's gun is scrapped with room for its scrap only: the rest is owed."""
        g = self.raid()
        ak = gun("ak74", ammo_q=ammo_q, mods=mods, placement="other inventory")
        box = [ak]
        g.bag_cells = 2
        g.window = 1.0                # a window the rounds can't stay in: they wait
        g.open_inventory(container=box)
        self.scrap(g, ak)
        self.assertEqual(box, [])
        self.assertEqual(g.count("scrap_weapon"), 69)
        return g

    def owed(self, g):
        return sorted((e["item"], e["quantity"], e.get("raid")) for e in g.files.get("owed", []))

    def test_leftovers_wait_for_room_and_a_closed_inventory(self):
        g = self.leftover_raid(mods={"magazine": "mod_mag_ak_30", "scope": "mod_scope_pso"})
        self.assertTrue(self.said(g, "The rest comes once your bag has room"), g.notices)
        self.assertEqual(self.owed(g), [("ammo_545x39", 30, True), ("mod_mag_ak_30", 1, True),
                                        ("mod_scope_pso", 1, True)])
        g.bag_cells = 20
        g.step(2)  # the inventory is still open
        self.assertEqual(g.count("mod_scope_pso"), 0)
        g.close_inventory()
        g.bag_cells = 2
        g.step(2)  # closed, but no room
        self.assertEqual(g.count("mod_scope_pso"), 0)
        g.bag_cells = 20
        g.step(2)
        self.assertEqual(g.count("mod_scope_pso"), 1)
        self.assertEqual(g.count("mod_mag_ak_30"), 1)
        self.assertEqual(g.count("ammo_545x39"), 30)
        self.assertEqual(g.files.get("owed"), [])
        self.assertTrue(self.said(g, "are in your bag now"), g.notices)
        self.ok(g)

    def test_part_of_a_leftover_stack_is_kept(self):
        # 100 rounds wait; room comes for one stack of 60: then 40 are owed, not 100 or none
        g = self.leftover_raid(ammo_q=100)
        self.assertEqual(self.owed(g), [("ammo_545x39", 100, True)])
        g.close_inventory()
        g.bag_cells = 3
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 60)
        self.assertEqual(self.owed(g), [("ammo_545x39", 40, True)])
        self.assertTrue(self.said(g, "the rest still don't fit"), g.notices)
        g.bag_cells = 10
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 100)
        self.assertEqual(g.files["owed"], [])
        self.ok(g)

    def test_extracting_keeps_the_leftovers_for_the_hideout(self):
        g = self.leftover_raid()
        g.extract()
        self.assertEqual(self.owed(g), [("ammo_545x39", 30, False)])
        g.bag_cells = 60
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 30)
        self.assertEqual(g.files["owed"], [])
        self.ok(g)

    def test_kept_leftovers_wait_for_the_hideout_and_survive_a_death(self):
        g = self.leftover_raid()
        g.extract()  # the bag is still full in the hideout: they wait
        g.step(2)
        self.assertEqual(self.owed(g), [("ammo_545x39", 30, False)])
        g.bag_cells = 60
        g.enter_raid()  # room now, but in a raid: kept leftovers are given only in the hideout
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 0)
        g.die()
        self.assertEqual(self.owed(g), [("ammo_545x39", 30, False)])
        g.enter_hub()
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 30)
        self.ok(g)

    def test_a_death_loses_this_raids_leftovers(self):
        for keep in (True, False):
            g = self.leftover_raid()
            g.keep_on_death = keep
            g.die()
            self.assertEqual(g.files.get("owed"), [])
            g.enter_hub()
            g.bag_cells = 60
            g.step(2)
            self.assertEqual(g.count("ammo_545x39"), 0)
            self.ok(g)

    def test_quit_after_a_save_in_the_raid_gives_nothing_twice(self):
        # a gun carried into the raid is scrapped; the game saves (a trade does), then the player quits:
        # the game gives the gun back with its parts, so its leftovers must not be given as well
        g = self.game()
        ak = gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso"}, placement="weapon slot 1")
        g.slots["weapon slot 1"] = ak
        g.bag_cells = 2
        g.enter_raid()
        g.open_inventory()
        self.scrap(g, ak)
        self.assertIsNone(g.slots["weapon slot 1"])
        self.assertEqual(self.owed(g), [("ammo_545x39", 30, True), ("mod_scope_pso", 1, True)])
        g.save()
        g.load()
        g.bag_cells = 60
        g.step(2)
        back = g.slots["weapon slot 1"]
        self.assertEqual((back["item"], back["mods"]["scope"], back["ammo_quantity"]), ("ak74", "mod_scope_pso", 30))
        self.assertEqual(g.count("mod_scope_pso"), 0)
        self.assertEqual(g.count("ammo_545x39"), 0)
        self.assertEqual(g.files.get("owed"), [])
        self.ok(g)

    def test_leftovers_of_one_save_dont_go_to_another(self):
        g = self.leftover_raid()
        g.close_inventory()
        g.fire("raid_extracted", "player", "forest")  # kept...
        g.files = {}  # ...but another save is loaded from the menu
        g.bag = []
        g.bag_cells = 60
        g.enter_hub()
        g.step(2)
        self.assertEqual(g.count("ammo_545x39"), 0)
        self.ok(g)

    def test_an_unknown_leftover_waits_and_a_bad_one_is_dropped(self):
        g = self.game()
        g.files["owed"] = [{"item": "mod_from_a_mod_turned_off", "quantity": 2, "raid": False},
                           {"item": "ammo_545x39", "quantity": -3}, "junk",
                           {"item": "ammo_545x39", "quantity": 5}]  # an entry without "raid": kept
        g.enter_hub()  # the save is loaded
        g.step(2)
        self.assertEqual(g.files["owed"], [{"item": "mod_from_a_mod_turned_off", "quantity": 2, "raid": False}])
        self.assertEqual(g.count("ammo_545x39"), 5)
        self.ok(g)

    def test_a_reload_then_straight_into_a_raid_gives_nothing_twice(self):
        # as above, but the player loads and enters a raid at once, before any quiet second in the hideout
        g = self.game()
        ak = gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso"}, placement="weapon slot 1")
        g.slots["weapon slot 1"] = ak
        g.bag_cells = 2
        g.enter_raid()
        g.open_inventory()
        self.scrap(g, ak)
        g.save()
        g.load()
        g.bag_cells = 60
        g.enter_raid()
        g.step(2)
        self.assertEqual(g.count("mod_scope_pso"), 0)
        self.assertEqual(g.count("ammo_545x39"), 0)
        self.assertEqual(g.files.get("owed"), [])
        self.ok(g)

    def test_a_parts_own_mod_data_comes_back_with_it(self):
        data = {"qol_protect": True, "mymod_roll": 42}
        g = self.raid()
        m = gun("mosin", mods={"scope": "mod_scope_pso", "stock": "mod_mosin_stock_1"},
                parts_data={"scope": data})
        g.bag.append(m)
        g.open_inventory()
        self.scrap(g, m)
        scope = [l for l in g.bag if l["item"] == "mod_scope_pso"]
        stock = [l for l in g.bag if l["item"] == "mod_mosin_stock_1"]
        self.assertEqual([l.get("mod_data") for l in scope], [data])
        self.assertEqual([l.get("mod_data") for l in stock], [None])
        self.ok(g)

    def test_a_parts_own_mod_data_waits_with_it(self):
        data = {"mymod_roll": 7}
        g = self.raid()
        m = gun("mosin", mods={"scope": "mod_scope_pso"}, parts_data={"scope": data}, placement="other inventory")
        g.bag_cells = 1  # room for one stack of scrap (42) only
        g.open_inventory(container=[m])
        self.scrap(g, m)
        self.assertEqual([e.get("data") for e in g.files["owed"]], [data])
        g.extract()
        g.bag_cells = 60
        g.step(2)
        self.assertEqual([l.get("mod_data") for l in g.bag if l["item"] == "mod_scope_pso"], [data])
        self.ok(g)

    # -- room, as the screen shows it ----------------------------------------------------------------
    def test_room_is_checked_on_the_bag_as_shown_not_as_last_saved(self):
        # the bag was full when the inventory opened; the player moved its things into the crate
        g = self.raid()
        junk = [gun("pm", x=i) for i in range(5)]  # 5 x 2 cells
        g.bag += junk
        g.bag_cells = 10
        ak = gun("ak74", placement="other inventory", x=9)
        box = [ak]
        g.open_inventory(container=box)
        for j in junk:
            self.assertTrue(g.drag(j, "other inventory"))
        self.scrap(g, ak)
        self.assertNotIn(ak, box)
        self.assertEqual(g.count("scrap_weapon"), 69)
        self.assertGreater(g.screen_writes, 0)
        self.ok(g)

    def test_room_filled_on_screen_refuses_before_taking(self):
        g = self.raid()
        g.bag_cells = 10
        pms = [gun("pm", x=i, placement="other inventory") for i in range(5)]
        ak = gun("ak74", placement="other inventory", x=9)
        box = pms + [ak]
        g.open_inventory(container=box)
        for p in pms:
            self.assertTrue(g.drag(p, "player inventory"))  # the bag is full now
        self.scrap(g, ak)
        self.assertIn(ak, box)
        self.assertEqual(g.files.get("owed", []), [])
        self.assertTrue(self.said(g, "Not enough room"), g.notices)
        self.ok(g)

    def test_a_second_gun_is_checked_against_the_first_ones_scrap(self):
        g = self.raid()
        g.bag_cells = 2
        a = gun("ak74", placement="other inventory", x=0)
        b = gun("ak74", placement="other inventory", x=4)
        box = [a, b]
        g.open_inventory(container=box)
        self.scrap(g, a)  # 50 + 19: room for 31 more, not for 69
        self.scrap(g, b)
        self.assertEqual(box, [b])
        self.assertEqual(g.count("scrap_weapon"), 69)
        self.assertTrue(self.said(g, "Not enough room"), g.notices)
        self.ok(g)

    def test_without_the_games_screen_save_nothing_is_lost(self):
        g = self.raid(missing_fns=("inventory_write_to_db",))
        g.bag_cells = 10
        pms = [gun("pm", x=i, placement="other inventory") for i in range(5)]
        ak = gun("ak74", placement="other inventory", x=9)
        box = pms + [ak]
        g.open_inventory(container=box)
        for p in pms:
            g.drag(p, "player inventory")
        self.scrap(g, ak)  # the check reads the bag as saved (empty): the scrap doesn't fit after all
        self.assertNotIn(ak, box)
        owed = sum(e["quantity"] for e in g.files.get("owed", []) if e["item"] == "scrap_weapon")
        self.assertEqual(owed, 69)
        self.assertEqual(g.count("scrap_weapon") + owed, 69)
        self.ok(g)

    # -- where the gun is -------------------------------------------------------------------------
    def test_a_gun_in_a_crate_and_in_a_weapon_slot(self):
        g = self.raid()
        a = gun("ak74", placement="other inventory")
        box = [a, gun("pm", x=5, placement="other inventory")]
        p = gun("pm", placement="weapon slot 2")
        g.slots["weapon slot 2"] = p
        g.open_inventory(container=box)
        self.scrap(g, a)
        self.assertEqual([l["item"] for l in box], ["pm"])
        self.scrap(g, p)
        self.assertIsNone(g.slots["weapon slot 2"])
        self.assertEqual(g.count("scrap_weapon"), field_amount(g, a) + field_amount(g, p))
        self.ok(g)

    def test_a_coop_guest_scraps_only_its_own_guns(self):
        g = self.raid()
        g.coop_active = True
        g.coop_host = False
        a = gun("ak74", placement="other inventory")
        box = [a]
        mine = gun("pm", x=7)
        g.bag.append(mine)
        g.open_inventory(container=box)
        self.scrap(g, a)
        self.assertEqual(box, [a])
        self.assertTrue(self.said(g, "only the host scraps items in containers"), g.notices)
        self.scrap(g, mine)
        self.assertNotIn(mine, g.bag)
        self.ok(g)

    def test_without_the_hover_event_the_placement_tells(self):
        g = self.raid()
        g.hover = False
        g.coop_active = True
        g.coop_host = False
        a = gun("ak74", placement="other inventory")
        box = [a]
        g.open_inventory(container=box)
        self.scrap(g, a)
        self.assertEqual(box, [a])
        g.coop_host = True
        self.scrap(g, a)
        self.assertEqual(box, [])
        self.ok(g)

    def test_a_stale_hover_on_an_equal_gun_doesnt_say_where_another_is(self):
        g = self.raid()
        g.coop_active = True
        g.coop_host = False
        mine = gun("ak74")
        g.bag.append(mine)
        theirs = gun("ak74", placement="other inventory")  # the same id and cell
        box = [theirs]
        g.open_inventory(container=box)
        g.fire("inventory_item_hover", mine, "player inventory")
        g.hover = False  # the menu opened without a hover (a pad button)
        self.scrap(g, theirs)
        self.assertEqual(box, [theirs])
        self.assertTrue(self.said(g, "only the host scraps"), g.notices)
        self.ok(g)

    def test_a_guest_cant_scrap_its_gun_once_dragged_into_a_crate(self):
        # the hover still says "player inventory" (seconds old), but the gun is in the crate now
        g = self.raid()
        g.coop_active = True
        g.coop_host = False
        mine = gun("ak74")
        g.bag.append(mine)
        box = []
        g.open_inventory(container=box)
        g.fire("inventory_item_hover", mine, "player inventory")   # hovered in the bag just before
        self.assertTrue(g.drag(mine, "other inventory"))
        g.hover = False  # picked with a pad button: no new hover
        g.pick(mine)
        self.assertEqual(box, [mine])
        self.assertTrue(self.said(g, "only the host scraps"), g.notices)
        self.ok(g)

    def test_the_trade_tables_are_refused_up_front(self):
        for table in ("buy inventory", "sell inventory"):
            g = self.raid()
            t = gun("ak74", placement=table)
            g.tables[table].append(t)
            g.open_inventory()
            g.trading = True
            g.pick(t)
            self.assertTrue(self.said(g, "not a trader's"), g.notices)
            self.assertFalse(any("Pick Scrap again" in n for n in g.notices), g.notices)
            self.ok(g)

    def test_a_stale_hover_on_an_equal_gun_doesnt_hide_the_sell_table(self):
        g = self.raid()
        mine = gun("ak74")
        g.bag.append(mine)
        t = gun("ak74", placement="sell inventory")  # the same id and cell, on the sell table
        g.tables["sell inventory"].append(t)
        g.open_inventory()
        g.trading = True
        g.fire("inventory_item_hover", mine, "player inventory")
        g.hover = False  # the menu opened without a hover (a pad button)
        g.pick(t)
        self.assertTrue(self.said(g, "not a trader's"), g.notices)
        self.assertFalse(any("Pick Scrap again" in n for n in g.notices), g.notices)
        self.ok(g)

    def test_while_trading_a_weapon_slot_gun_is_not_taken(self):
        g = self.raid()
        p = gun("pm", placement="weapon slot 1")
        g.slots["weapon slot 1"] = p
        g.open_inventory()
        g.trading = True
        self.scrap(g, p)
        self.assertIs(g.slots["weapon slot 1"], p)
        self.assertTrue(self.said(g, "move it to your bag first"), g.notices)
        self.ok(g)

    def test_a_stack_of_guns_is_refused(self):
        g = self.raid()
        two = gun("pm", quantity=2)
        g.bag.append(two)
        g.open_inventory()
        self.scrap(g, two)
        self.assertIn(two, g.bag)
        self.assertTrue(self.said(g, "one gun at a time"), g.notices)
        self.ok(g)

    def test_a_protected_gun_is_refused(self):
        g = self.raid()
        ak = gun("ak74")
        ak["fs_scrap_protected"] = True
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertIn(ak, g.bag)
        self.ok(g)

    def test_the_trader_stock_is_refused(self):
        g = self.raid()
        t = gun("ak74", placement="other inventory")
        g.trader_stock.append(t)
        g.open_inventory()
        g.trading = True
        self.scrap(g, t)
        self.assertEqual(g.trader_stock, [t])
        self.assertEqual(g.count("scrap_weapon"), 0)
        self.ok(g)

    # -- the hideout and the game's interface -----------------------------------------------------
    def test_in_the_hideout_a_leftover_row_opens_the_games_own_popup(self):
        for item in ("ak74", "canned_meat"):
            g = self.raid()
            g.room = "r_hub"                       # in the hideout before the mod heard of it: rows left
            loot = gun(item) if item == "ak74" else {"item": item, "quantity": 2.0, "durability": 100.0,
                                                      "x": 0.0, "y": 0.0, "rotation": 0.0,
                                                      "placement": "player inventory"}
            g.bag.append(loot)
            g.open_inventory()
            g.pick(loot)
            self.assertEqual([k for k, _ in g.vanilla_popups], ["scrap"])
            self.assertIs(g.vanilla_popups[0][1], loot)
            self.assertEqual(rows(g), [])
            self.assertIn(loot, g.bag)
            self.ok(g)

    def test_without_the_gml_interface_nothing_is_scrapped(self):
        g = self.raid(no_bridge=True)
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        g.pick(ak)
        self.assertEqual(len(g.vanilla_popups), 1)      # the game\'s own Scrap
        self.assertEqual(rows(g), [])
        self.assertIn(ak, g.bag)
        self.assertTrue(self.said(g, "Field Scrap is off"), g.notices)
        self.ok(g)

    def test_a_throw_while_finding_the_games_functions_leaves_it_off(self):
        g = self.raid(factory_throws=1)   # the rows are added on entering: the game reports this one error
        self.assertEqual(len(g.code_failures), 1)
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        g.step(2)
        g.pick(ak)
        self.assertEqual(len(g.vanilla_popups), 1)      # the game\'s own Scrap
        self.assertEqual(len(g.code_failures), 1)  # no more: the mod is off, not half on
        self.assertEqual(rows(g), [])
        self.assertIn(ak, g.bag)
        self.assertTrue(self.said(g, "Field Scrap is off: the game's functions could not be read"), g.notices)

    def test_a_missing_game_function_turns_it_off(self):
        for fn in ("scrap_get_quantity", "base_module_get_level"):
            g = self.raid(missing_fns=(fn,))
            ak = gun("ak74")
            g.bag.append(ak)
            g.open_inventory()
            g.pick(ak)           # no rows: the game's own menu as it is
            self.assertEqual(len(g.vanilla_popups), 1)
            self.assertEqual(rows(g), [])
            self.assertIn(ak, g.bag)
            self.assertTrue(self.said(g, "Field Scrap is off: the game's function %s was not found" % fn), g.notices)
            g.step(5)
            self.assertEqual(sum("Field Scrap is off" in n for n in g.notices), 1)   # said once
            self.ok(g)

    def test_optional_functions_may_be_missing(self):
        g = self.raid(missing_fns=("ui_inventory_check_weight", "ux_confirm_open"))
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertNotIn(ak, g.bag)
        self.ok(g)

    def test_the_shared_gml_interface_and_a_renamed_registry_entry(self):
        g = self.raid(shared_gml=True, registry_key="Field Scrap (copy)")
        ak = gun("ak74")
        g.bag.append(ak)
        g.open_inventory()
        self.scrap(g, ak)
        self.assertNotIn(ak, g.bag)
        self.ok(g)

    def test_long_gun_names_fit_the_notices(self):
        g = self.raid()
        g.names["ak74"] = "A" * 93
        g.names["scrap_weapon"] = "Weapon scrap"
        ak = gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso", "magazine": "mod_mag_ak_30"},
                 placement="other inventory")
        g.bag_cells = 2
        g.open_inventory(container=[ak])
        self.scrap(g, ak)
        self.assertTrue(self.said(g, "The rest comes"), g.notices)
        self.ok(g)  # no notice over 200 characters

    def test_long_gun_names_fit_the_scrap_with_parts_notices(self):
        g = self.raid()
        g.names["ak74"] = "A" * 60
        g.names["scrap_weapon"] = "Weapon scrap"
        g.names["scrap_material"] = "Material scrap"
        ak = gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso", "magazine": "mod_mag_ak_30"},
                 placement="other inventory")
        g.bag_cells = 2
        g.open_inventory(container=[ak])
        self.scrap_all(g, ak)
        self.assertTrue(self.said(g, "The rest comes"), g.notices)
        self.ok(g)

    def test_the_load_line_names_the_version(self):
        g = self.game()
        self.assertTrue(any(l.endswith("loaded v0.7.0") for l in g.logs), g.logs)


def hideout_amount(g, loot, kind):
    room, g.room = g.room, "r_hub"
    try:
        return max(1, min(999, g.g_scrap_get_quantity(kind, loot)))
    finally:
        g.room = room


class OptionTests(Base):
    """The two options: off at first, then as v0.5.1; the other tests all run with both off."""
    ON = {"no_forge": "field_scrap:no_forge", "full": "field_scrap:full_amount"}

    def with_on(self, *keys, **kw):
        g = self.game(saved_settings={self.ON[k]: True for k in keys}, **kw)
        return g

    def test_both_are_off_at_first(self):
        g = self.game()
        self.assertEqual([d["default"] for d in g.settings.values()], [False, False])
        self.assertEqual(sorted(g.settings), sorted(self.ON.values()))
        self.assertEqual(g.labels(), ["Field Scrap: No Forge needed [OFF]", "Field Scrap: 100% scrap [OFF]"])
        g.base_level[8] = 2
        g.enter_raid()
        self.assertEqual(rows(g), [])
        self.ok(g)

    def test_no_forge_gives_the_rows_at_any_level_and_the_raid_amount(self):
        for level in (0, 1, 2, 3, 4):
            g = self.with_on("no_forge")
            g.base_level[8] = level
            g.enter_raid()
            self.assertEqual(rows(g), SCRAPPABLE)
            ak = gun("ak74")
            g.bag = [ak]
            g.open_inventory()
            want = field_amount(g, ak)
            self.scrap(g, ak)
            self.assertEqual(g.count("scrap_weapon"), want)
            self.ok(g)

    def test_full_amount_alone_still_needs_the_forge(self):
        g = self.with_on("full")
        g.base_level[8] = 2
        g.enter_raid()
        self.assertEqual(rows(g), [])

    def test_full_amount_gives_the_hideout_amount_for_every_type(self):
        for item in ("ak74", "gun_material", "mod_scope_pso", "vest_6b2", "canned_meat", "bandage", "ammo_545x39", "bolts"):
            for level, dur, q in ((0, 100, 1), (3, 37, 3), (4, 81, 4)):
                g = self.with_on("no_forge", "full")
                g.base_level[8] = level
                g.G["sk_k"][68] = 1.4
                g.skills.add("scraplord")
                g.bag_cells = 400
                g.enter_raid()
                kind = ITEMS[item][1]
                loot = gun(item, durability=float(dur)) if ITEMS[item][0] == "weapon" else loot_of(item, quantity=q, durability=dur)
                g.bag = [loot]
                g.open_inventory()
                want = hideout_amount(g, loot, kind)
                self.assertGreater(want, field_amount(g, loot, kind) - 1)
                self.scrap(g, loot)
                self.assertEqual(g.count("scrap_" + kind), want, (item, level, dur, q))
                self.assertFalse([l for l in g.logs if "raid amount given" in l])
                self.ok(g)

    def test_full_amount_counts_for_each_part_too(self):
        g = self.with_on("full")
        g.enter_raid()
        ak = gun("ak74", mods={"scope": "mod_scope_pso"})
        g.bag = [ak]
        g.open_inventory()
        want = hideout_amount(g, ak, "weapon")
        part = hideout_amount(g, loot_of("mod_scope_pso"), "material")
        self.scrap_all(g, ak)
        self.assertEqual((g.count("scrap_weapon"), g.count("scrap_material")), (want, part))
        self.ok(g)

    def test_full_amount_falls_back_to_the_games_amount(self):
        # the game's sum changed; a value can't be read; a function is gone
        def changed(g):
            old = g.G["scrap_get_quantity"].fn
            g.G["scrap_get_quantity"].fn = lambda t, l: old(t, l) + 7
        def no_bonus(g):
            g.G["sk_k"] = None
        for spoil, kw, want in ((changed, {}, 7), (None, {"missing_fns": ["item_get_value"]}, 0)):
            g = self.with_on("full", **kw)
            if spoil:
                spoil(g)
            g.enter_raid()
            ak = gun("ak74")
            g.bag = [ak]
            g.open_inventory()
            field = field_amount(g, ak) + want
            self.scrap(g, ak)
            self.assertEqual(g.count("scrap_weapon"), field)
            self.assertTrue([l for l in g.logs if "raid amount given" in l], g.logs)
            self.ok(g)

    def test_a_button_changes_its_option_for_every_save(self):
        g = Game(strict_and_or=self.STRICT)           # on the title screen
        g.press("full_amount")
        self.assertEqual(g.labels(), ["Field Scrap: No Forge needed [OFF]", "Field Scrap: 100% scrap [ON]"])
        self.assertEqual(g.saved_settings, {self.ON["full"]: True})
        self.assertEqual(g.messages, ["Field Scrap: 100% scrap [ON]"])     # the page keeps the old text
        g.press("no_forge")
        g.press("full_amount")
        self.assertEqual(g.labels(), ["Field Scrap: No Forge needed [ON]", "Field Scrap: 100% scrap [OFF]"])
        g.reload_mods()
        self.assertEqual(g.labels(), ["Field Scrap: No Forge needed [ON]", "Field Scrap: 100% scrap [OFF]"])
        self.assertEqual(g.code_failures, [])

    def test_labels_come_right_when_the_settings_load_after_the_mod(self):
        g = Game(strict_and_or=self.STRICT, saved_settings={self.ON["full"]: True}, settings_ready=False)
        self.assertIn("Field Scrap: 100% scrap [OFF]", g.labels())
        g.press("full_amount")                         # refused: the game isn't ready
        self.assertEqual(g.saved_settings, {self.ON["full"]: True})
        self.assertIn("can't be changed now", g.messages[-1])
        g.settings_ready = True
        g.fire("draw_gui")
        self.assertIn("Field Scrap: 100% scrap [ON]", g.labels())
        g.press("full_amount")
        self.assertIn("Field Scrap: 100% scrap [OFF]", g.labels())
        self.assertEqual(g.code_failures, [])

    def test_a_guest_has_the_hosts_choice_not_its_own(self):
        g = self.with_on("full")
        g.coop_active, g.coop_host = True, False
        g.base_level[8] = 2
        g.enter_raid()
        self.assertEqual(rows(g), [])
        g.host_sets(self.ON["no_forge"], True)        # arrives during the raid
        g.step(0.5)
        self.assertEqual(rows(g), SCRAPPABLE)
        ak = gun("ak74")
        g.bag = [ak]
        g.open_inventory()
        want = field_amount(g, ak)                     # its own 100% doesn't count
        self.scrap(g, ak)
        self.assertEqual(g.count("scrap_weapon"), want)
        g.host_sets(self.ON["no_forge"], False)
        g.step(0.5)
        self.assertEqual(rows(g), [])
        self.assertFalse(any(a == ALL for a, m, c in g.actions))
        self.ok(g)

    def test_a_change_in_the_hideout_adds_no_rows_there(self):
        g = self.game()
        g.press("no_forge")
        g.step(1)
        self.assertEqual(mine(g), [])
        self.ok(g)

    def test_the_options_are_in_the_players_language(self):
        for lang, want in (("korean", ["대장간 없이 사용", "폐기물 100%", "꺼짐"]), ("corean", ["대장간 없이 사용", "폐기물 100%", "꺼짐"]),
                           ("chinese_simplified", ["无需锻造台", "100%废料", "关"]),
                           ("chinese_traditional", ["不需要鍛造爐", "100% 廢料", "關閉"]), ("german", ["No Forge needed", "100% scrap", "OFF"])):
            g = Game(strict_and_or=self.STRICT, lang=lang)
            self.assertEqual(g.labels(), ["Field Scrap: %s [%s]" % (w, want[2]) for w in want[:2]])
            self.assertEqual([d["label"] for d in g.settings.values()], ["Field Scrap: " + w for w in want[:2]])
            g.set_language("english")
            self.assertEqual(g.labels()[0], "Field Scrap: No Forge needed [OFF]")
            self.assertEqual(g.code_failures, [])


    def test_the_answers_to_a_click_and_the_server_settings_are_in_the_players_language(self):
        en = (["Off", "On"], "100% scrap [ON]", "this option can't be changed now. In co-op only the host can.")
        ko = (["꺼짐", "켜짐"], "폐기물 100% [켜짐]", "지금은 이 옵션을 바꿀 수 없습니다. 협동에서는 호스트만 바꿀 수 있습니다.")
        for lang, (labels, on, refused) in {
                "english": en, "german": en, "korean": ko, "corean": ko,
                "chinese_simplified": (["关", "开"], "100%废料 [开]", "现在无法更改此选项。合作中只有主机可以更改。"),
                "chinese_traditional": (["關閉", "開啟"], "100% 廢料 [開啟]",
                                        "目前無法變更此選項。合作中只有主機可以變更。")}.items():
            g = Game(strict_and_or=self.STRICT, lang=lang)
            self.assertEqual([list(d["labels"]) for d in g.settings.values()], [labels, labels], lang)
            g.press("full_amount")
            g.coop_active, g.coop_host = True, False
            g.press("full_amount")
            self.assertEqual(g.messages, ["Field Scrap: " + on, "Field Scrap: " + refused], lang)
            self.assertEqual(g.code_failures, [])


class OptionNoShortCircuit(OptionTests):
    STRICT = True


# The player's texts in each language: the names the game gives the items, then what each scene in
# LanguageTests.scenes shows. "corean" is the mod Vanilla Korean Translation Revision.
KO_NAMES = {"ak74": "AK-74", "pm": "권총", "gun_none": "장난감 총", "canned_meat": "고기 통조림",
            "mod_scope_pso": "조준경", "mod_mag_ak_30": "탄창", "ammo_545x39": "소총탄",
            "scrap_weapon": "무기 폐기물", "scrap_material": "자재 폐기물", "scrap_food": "음식 폐기물"}
ZH_NAMES = {"ak74": "AK-74", "pm": "手枪", "gun_none": "玩具枪", "canned_meat": "肉罐头",
            "mod_scope_pso": "瞄具", "mod_mag_ak_30": "弹匣", "ammo_545x39": "步枪弹",
            "scrap_weapon": "枪械废料", "scrap_material": "废料", "scrap_food": "食物废料"}
ZHT_NAMES = {"ak74": "AK-74", "pm": "手槍", "gun_none": "玩具槍", "canned_meat": "肉罐頭",
             "mod_scope_pso": "瞄準鏡", "mod_mag_ak_30": "彈匣", "ammo_545x39": "步槍彈",
             "scrap_weapon": "廢武器", "scrap_material": "廢材料", "scrap_food": "廢食物"}
EN_NAMES = {"ak74": "AK-74", "pm": "PM", "gun_none": "Toy gun", "canned_meat": "Canned meat",
            "mod_scope_pso": "PSO", "mod_mag_ak_30": "AK magazine", "ammo_545x39": "5.45x39",
            "scrap_weapon": "Scrap weapon", "scrap_material": "Scrap material", "scrap_food": "Scrap food"}
EN = {
    "row": "Scrap with parts",
    "plain": "Scrapped AK-74: +69 Scrap weapon, and its 2 parts and 30 rounds back.",
    "one part": "Scrapped AK-74: +69 Scrap weapon, and its 1 part back.",
    "rounds": "Scrapped AK-74: +69 Scrap weapon, and its 30 rounds back.",
    "bare": "Scrapped AK-74: +69 Scrap weapon.",
    "stack": "Scrapped 4 Canned meat: +24 Scrap food.",
    "all": "Scrapped AK-74 and its 2 parts: +69 Scrap weapon and 5 Scrap material, and its 30 rounds back.",
    "all, one part": "Scrapped AK-74 and its 1 part: +69 Scrap weapon and 4 Scrap material.",
    "later": "Scrapped AK-74: +69 Scrap weapon. The rest comes once your bag has room (inventory closed).",
    "some given": "Some items from your scrapping are in your bag now; the rest still don't fit.",
    "given": "Items from your scrapping are in your bag now.",
    "no room": "Not enough room in your bag for 69 Scrap weapon.",
    "trader": "Only items you carry or find in a raid can be scrapped: not a trader's or the stash's.",
    "guest": "In co-op only the host scraps items in containers: move it to your bag first.",
    "gun stack": "Scrap one gun at a time: split the stack first.",
    "protected": "AK-74 is protected from scrapping.",
    "no scrap": "Toy gun can't be scrapped.",
    "no scrap item": "AK-74 can't be scrapped: the game has no scrap item for it.",
    "no amount": "AK-74 can't be scrapped: the game gives no amount for it.",
    "not taken": "AK-74 can't be taken from there: move it to your bag first.",
    "hideout": "In the hideout the game's own Scrap works: open the menu again.",
    "off": "Field Scrap is off: the game's function scrap_get_item was not found.",
    "no list": "Field Scrap is off: the game's item list could not be read.",
}
KO = {
    "row": "부착물까지 스크랩",
    "plain": "AK-74 폐기 완료. 무기 폐기물 69개를 얻었습니다. 부착물 2개와 탄약 30발도 돌려받았습니다.",
    "one part": "AK-74 폐기 완료. 무기 폐기물 69개를 얻었습니다. 부착물 1개도 돌려받았습니다.",
    "rounds": "AK-74 폐기 완료. 무기 폐기물 69개를 얻었습니다. 탄약 30발도 돌려받았습니다.",
    "bare": "AK-74 폐기 완료. 무기 폐기물 69개를 얻었습니다.",
    "stack": "고기 통조림 4개 폐기 완료. 음식 폐기물 24개를 얻었습니다.",
    "all": "AK-74 및 부착물 2개 폐기 완료. 무기 폐기물 69개, 자재 폐기물 5개를 얻었습니다. 탄약 30발도 돌려받았습니다.",
    "all, one part": "AK-74 및 부착물 1개 폐기 완료. 무기 폐기물 69개, 자재 폐기물 4개를 얻었습니다.",
    "later": "AK-74 폐기 완료. 무기 폐기물 69개를 얻었습니다. 나머지는 소지품 화면을 닫고 가방에 공간이 생기면 들어옵니다.",
    "some given": "폐기로 얻은 물품 일부를 가방에 넣었습니다. 나머지는 아직 공간이 부족합니다.",
    "given": "폐기로 얻은 물품을 가방에 넣었습니다.",
    "no room": "가방 공간이 부족합니다: 무기 폐기물 69개",
    "trader": "소지하거나 레이드에서 찾은 물품만 폐기할 수 있습니다. 상인과 보관함의 물품은 폐기할 수 없습니다.",
    "guest": "협동에서는 호스트만 컨테이너 안의 물품을 폐기할 수 있습니다. 먼저 가방으로 옮기세요.",
    "gun stack": "총기는 한 번에 하나만 폐기할 수 있습니다. 먼저 스택을 나누세요.",
    "protected": "AK-74: 폐기되지 않도록 보호된 물품입니다.",
    "no scrap": "장난감 총: 폐기할 수 없는 물품입니다.",
    "no scrap item": "AK-74: 해당하는 폐기물이 게임에 없어 폐기할 수 없습니다.",
    "no amount": "AK-74: 폐기물 수량이 정해져 있지 않아 폐기할 수 없습니다.",
    "not taken": "AK-74: 여기서는 꺼낼 수 없습니다. 먼저 가방으로 옮기세요.",
    "hideout": "기지에서는 게임의 기본 스크랩을 사용합니다. 메뉴를 다시 여세요.",
    "off": "Field Scrap이 꺼져 있습니다: 필요한 게임 기능을 찾지 못했습니다. 자세한 내용은 mod_logs/field_scrap.log에 있습니다.",
    "no list": "Field Scrap이 꺼져 있습니다: 게임의 물품 목록을 읽지 못했습니다.",
}
ZH = {
    "row": "连同配件分解",
    "plain": "已分解AK-74，获得69个枪械废料，并退回2个配件和30发弹药。",
    "one part": "已分解AK-74，获得69个枪械废料，并退回1个配件。",
    "rounds": "已分解AK-74，获得69个枪械废料，并退回30发弹药。",
    "bare": "已分解AK-74，获得69个枪械废料。",
    "stack": "已分解4个肉罐头，获得24个食物废料。",
    "all": "已分解AK-74和2个配件，获得69个枪械废料和5个废料，并退回30发弹药。",
    "all, one part": "已分解AK-74和1个配件，获得69个枪械废料和4个废料。",
    "later": "已分解AK-74，获得69个枪械废料。其余物品会在关闭物品栏且背包有空间后放入。",
    "some given": "分解所得的部分物品已放入背包，其余的仍然放不下。",
    "given": "分解所得的物品已放入背包。",
    "no room": "背包空间不足，放不下69个枪械废料。",
    "trader": "只能分解自己携带或在突袭中找到的物品，商人和库存中的物品不能分解。",
    "guest": "合作中只有主机能分解容器里的物品：请先移到背包。",
    "gun stack": "一次只能分解一把枪：请先分开。",
    "protected": "AK-74已受保护，无法分解。",
    "no scrap": "玩具枪无法分解。",
    "no scrap item": "AK-74无法分解：游戏中没有对应的废料。",
    "no amount": "AK-74无法分解：游戏没有给出废料数量。",
    "not taken": "无法从那里取出AK-74：请先移到背包。",
    "hideout": "在地堡中请使用游戏自带的分解：请重新打开菜单。",
    "off": "Field Scrap已关闭：找不到所需的游戏功能。详情见mod_logs/field_scrap.log。",
    "no list": "Field Scrap已关闭：无法读取游戏的物品列表。",
}
ZHT = {
    "row": "連同配件分解",
    "plain": "已分解「AK-74」，獲得 69 個廢武器，並退回 2 個配件與 30 發彈藥。",
    "one part": "已分解「AK-74」，獲得 69 個廢武器，並退回 1 個配件。",
    "rounds": "已分解「AK-74」，獲得 69 個廢武器，並退回 30 發彈藥。",
    "bare": "已分解「AK-74」，獲得 69 個廢武器。",
    "stack": "已分解 4 個「肉罐頭」，獲得 24 個廢食物。",
    "all": "已分解「AK-74」與 2 個配件，獲得 69 個廢武器與 5 個廢材料，並退回 30 發彈藥。",
    "all, one part": "已分解「AK-74」與 1 個配件，獲得 69 個廢武器與 4 個廢材料。",
    "later": "已分解「AK-74」，獲得 69 個廢武器。其餘物品會在關閉背包畫面且背包有空間後放入。",
    "some given": "分解所得的物品有一部分已加入背包，其餘的仍然放不下。",
    "given": "分解所得的物品已加入背包。",
    "no room": "背包空間不足，放不下 69 個廢武器。",
    "trader": "只能分解自己攜帶或在突襲中找到的物品，商人與儲藏中的物品無法分解。",
    "guest": "合作中只有主機能分解容器裡的物品，請先移到背包。",
    "gun stack": "一次只能分解一把槍，請先分割堆疊。",
    "protected": "「AK-74」已受保護，無法分解。",
    "no scrap": "「玩具槍」無法分解。",
    "no scrap item": "「AK-74」無法分解：遊戲中沒有對應的廢料。",
    "no amount": "「AK-74」無法分解：遊戲未提供廢料數量。",
    "not taken": "無法從那裡取出「AK-74」，請先移到背包。",
    "hideout": "在掩體中可使用遊戲內建的分解功能，請重新開啟選單。",
    "off": "Field Scrap 已關閉：找不到所需的遊戲功能。詳情請見 mod_logs/field_scrap.log。",
    "no list": "Field Scrap 已關閉：無法讀取遊戲的物品清單。",
}
TEXTS = {"english": (EN_NAMES, EN), "german": (EN_NAMES, EN), "korean": (KO_NAMES, KO), "corean": (KO_NAMES, KO),
         "chinese_simplified": (ZH_NAMES, ZH), "chinese_traditional": (ZHT_NAMES, ZHT)}


class LanguageTests(Base):
    def lang_raid(self, lang, **kw):
        g = self.game(lang=lang, **kw)
        g.names = dict(TEXTS[lang][0])
        g.enter_raid()
        return g

    def crate(self, g, loot):
        loot["placement"] = "other inventory"
        g.open_inventory(container=[loot])
        return loot

    def scenes(self, lang):
        """Every notice the mod can show, and its own menu row: {scene: text}."""
        out = {}
        logs = []
        both = {"scope": "mod_scope_pso", "magazine": "mod_mag_ak_30"}
        one = {"scope": "mod_scope_pso"}

        def last(g, scene, n=1):
            self.assertEqual(len(g.notices), n, (scene, g.notices))
            self.ok(g)
            out[scene] = g.notices[-1]
            logs.extend(g.logs)

        g = self.lang_raid(lang)
        row = g.loot_action_get_array(gun("ak74"))[1]
        out["row"] = row
        for scene, loot, action in (
                ("plain", gun("ak74", ammo_q=30, mods=both), "Scrap"), ("one part", gun("ak74", mods=one), "Scrap"),
                ("rounds", gun("ak74", ammo_q=30), "Scrap"), ("bare", gun("ak74"), "Scrap"),
                ("stack", loot_of("canned_meat", quantity=4), "Scrap"),
                ("all", gun("ak74", ammo_q=30, mods=both), row), ("all, one part", gun("ak74", mods=one), row),
                ("gun stack", gun("pm", quantity=2), "Scrap"), ("no scrap", gun("gun_none"), row)):
            g = self.lang_raid(lang)
            g.bag.append(loot)
            g.open_inventory()
            self.assertTrue(g.pick(loot, action), scene)
            last(g, scene)

        g = self.lang_raid(lang)
        g.bag_cells = 2
        g.window = 1.0
        self.scrap(g, self.crate(g, gun("ak74", ammo_q=100)))
        last(g, "later")
        g.close_inventory()
        g.bag_cells = 3
        g.step(1)
        last(g, "some given", 2)
        g.bag_cells = 10
        g.step(1)
        last(g, "given", 3)

        g = self.lang_raid(lang)
        g.bag_cells = 1
        self.scrap(g, self.crate(g, gun("ak74")))
        last(g, "no room")
        g = self.lang_raid(lang)
        t = gun("ak74", placement="sell inventory")
        g.tables["sell inventory"].append(t)
        g.open_inventory()
        self.scrap(g, t)
        last(g, "trader")
        g = self.lang_raid(lang)
        g.coop_active, g.coop_host = True, False
        self.scrap(g, self.crate(g, gun("ak74")))
        last(g, "guest")
        g = self.lang_raid(lang)
        g.take_refuses = True
        self.scrap(g, self.crate(g, gun("ak74")))
        last(g, "not taken")
        g = self.lang_raid(lang)
        ak = self.crate(g, gun("ak74"))
        ak["fs_scrap_protected"] = True
        self.scrap(g, ak)
        last(g, "protected")
        for scene, fn, value in (("no scrap item", "scrap_get_item", "none"),
                                 ("no amount", "scrap_get_quantity", None)):
            g = self.game(lang=lang)
            g.names = dict(TEXTS[lang][0])
            g.G[fn] = fsmock.GmlMethod(lambda *a, v=value: v, fn)
            g.enter_raid()
            self.scrap(g, self.crate(g, gun("ak74")))
            last(g, scene)

        g = self.lang_raid(lang, missing_fns=("ux_confirm_open",))
        g.room = "r_hub"
        self.scrap(g, self.crate(g, gun("ak74")))
        last(g, "hideout")
        last(self.lang_raid(lang, missing_fns=("scrap_get_item",)), "off")
        g = self.game(lang=lang)
        g.G["item_data"] = 0.0
        g.enter_raid()
        last(g, "no list")
        return out, logs

    def test_every_text_is_in_the_players_language(self):
        for lang, (_names, want) in TEXTS.items():
            got, logs = self.scenes(lang)
            self.assertEqual(got, want, lang)
            if want is EN:
                continue
            for scene, text in got.items():
                plain = re.sub(r"Field Scrap|mod_logs/field_scrap\.log|AK-74", "", text)
                self.assertIsNone(re.search("[A-Za-z]", plain), (lang, scene, text))
                other = "[\u4e00-\u9fff]" if want is KO else "[\uac00-\ud7a3]"
                self.assertIsNone(re.search(other, text), (lang, scene, text))
            # the log stays English: only the names the game gives are in the player's language
            for line in logs:
                for name in sorted(_names.values(), key=len, reverse=True):
                    line = line.replace(name, "")
                self.assertTrue(line.isascii(), (lang, line))

    def test_the_texts_have_the_same_scenes_and_keep_their_numbers(self):
        for lang, (_names, want) in TEXTS.items():
            self.assertEqual(want.keys(), EN.keys(), lang)
            for scene in EN:
                self.assertEqual(sorted(re.findall(r"\d+", want[scene])), sorted(re.findall(r"\d+", EN[scene])),
                                 (lang, scene))

    def parts_rows(self, g):
        return [(a, m) for a, m, _c in g.actions if a != "Scrap"]

    def test_a_language_switch_renames_the_parts_row_and_only_it(self):
        g = self.lang_raid("english")
        before = mine(g)
        for lang in ("korean", "corean", "chinese_simplified", "chinese_traditional", "german", "corean", "english"):
            g.set_language(lang)
            g.names = dict(TEXTS[lang][0])
            row = TEXTS[lang][1]["row"]
            self.assertEqual(self.parts_rows(g), [(row, "category:weapon")], lang)
            self.assertEqual(g.loot_action_get_array(gun("ak74")), ["Scrap", row], lang)
            self.assertEqual(mine(g), before)          # the row shared with the game keeps its name
            ak = gun("ak74", mods={"scope": "mod_scope_pso"})
            g.bag.append(ak)
            g.open_inventory()
            self.assertTrue(g.pick(ak, row))
            self.assertNotIn(ak, g.bag)
            self.assertEqual(g.notices[-1], TEXTS[lang][1]["all, one part"])
            self.assertEqual(g.count("mod_scope_pso"), 0)
            g.close_inventory()
            g.bag = []
        self.ok(g)

    def test_a_switch_between_languages_with_the_same_text_touches_no_row(self):
        g = self.lang_raid("korean")
        scans = g.action_scans
        g.set_language("corean")
        self.assertEqual(g.action_scans, scans)
        self.ok(g)
        for lang in TEXTS:                             # the same language picked again
            g = self.lang_raid(lang)
            scans = g.action_scans
            g.set_language(lang)
            self.assertEqual(g.action_scans, scans, lang)
            self.ok(g)

    def test_a_switch_in_the_hideout_adds_no_row_and_the_next_raid_has_the_new_one(self):
        g = self.lang_raid("korean")
        g.enter_hub()
        self.assertEqual(g.actions, [])                # removed under the name it was added with
        g.set_language("english")
        self.assertEqual(g.actions, [])
        g.enter_raid()
        self.assertEqual(self.parts_rows(g), [(ALL, "category:weapon")])
        g.set_language("corean")
        g.enter_hub()
        self.assertEqual(g.actions, [])
        self.ok(g)

    def test_a_menu_open_during_the_switch_still_answers(self):
        for name in (EN["row"], KO["row"], ZH["row"], ZHT["row"]):
            for lang in TEXTS:
                g = self.lang_raid(lang)
                ak = gun("ak74", mods={"scope": "mod_scope_pso"})
                g.bag.append(ak)
                g.open_inventory()
                g.fire("item_action", ak, name)
                self.assertNotIn(ak, g.bag)
                self.assertEqual(g.count("mod_scope_pso"), 0, (name, lang))   # scrapped with the gun
                self.ok(g)

    def test_long_names_fit_the_notices(self):
        for lang in TEXTS:
            for action, n in (("Scrap", 93), (TEXTS[lang][1]["row"], 60)):
                g = self.lang_raid(lang)
                g.names["ak74"] = "A" * n
                g.bag_cells = 2
                ak = self.crate(g, gun("ak74", ammo_q=30, mods={"scope": "mod_scope_pso", "magazine": "mod_mag_ak_30"}))
                self.assertTrue(g.pick(ak, action))
                self.assertEqual(len(g.notices), 1)
                self.ok(g)                             # no notice over 200 characters


class LanguageNoShortCircuit(LanguageTests):
    STRICT = True


class NoShortCircuit(FieldScrapTests):
    STRICT = True


class Fuzz(unittest.TestCase):
    """Random play in a raid (drags, the inventory opened and closed, room changing), then extraction
    and the hideout: no code failure, and every unit the mod makes is in the bag or owed, then given."""

    def run_seed(self, seed, strict):
        rnd = random.Random(seed)
        g = Game(strict_and_or=strict)
        g.enter_hub()
        g.enter_raid()
        g.bag_cells = rnd.choice([12, 20, 40, 60])
        g.add_merges = rnd.random() < 0.3
        g.check_merges = rnd.random() < 0.8
        g.space_lies = rnd.random() < 0.2
        g.hover = rnd.random() < 0.8
        g.base_level[8] = rnd.choice([3, 4])
        if rnd.random() < 0.3:
            g.skills.add("scraplord")
        box = []
        g.open_inventory(container=box)
        made = 0
        # every gun the mod takes must come back as exactly its scrap, parts and rounds
        expected = {}
        real_take = g.take
        g.nongun_scraps = 0
        g.all_scraps = 0
        g.last_action = "Scrap"
        real_pick = g.pick

        def pick(loot, action="Scrap"):
            g.last_action = action
            return real_pick(loot, action)
        g.pick = pick

        def take(loot):
            kind = g.g_item_get_scrap(loot["item"])
            full = field_amount(g, loot, kind)
            ok = real_take(loot)
            if ok:
                if ITEMS[loot["item"]][0] != "weapon":
                    g.nongun_scraps += 1
                sid = fsmock.SCRAP_ITEM[kind]
                expected[sid] = expected.get(sid, 0) + full
                if loot["item"] in expected:          # something the mod gave, scrapped in turn
                    expected[loot["item"]] -= loot["quantity"]
                if ITEMS[loot["item"]][0] == "weapon":
                    for part in loot["mods"].values():
                        if part != "no_item" and g.last_action == ALL:
                            g.all_scraps += 1
                            expected["scrap_material"] = expected.get("scrap_material", 0) + part_amount(g, part)
                        elif part != "no_item":
                            expected[part] = expected.get(part, 0) + 1
                    if loot["ammo_quantity"] >= 1:
                        expected[loot["ammo_id"]] = expected.get(loot["ammo_id"], 0) + int(loot["ammo_quantity"])
            return ok
        g.take = take

        def held(item, with_box=True):
            places = g.bag + [v for v in g.slots.values() if v] + (box if with_box else [])
            n = sum(l["quantity"] for l in places if l["item"] == item)
            return n + sum(e["quantity"] for e in g.files.get("owed", []) if e["item"] == item)

        for _ in range(80):
            op = rnd.randrange(12)
            if op == 11:                              # something else found in the crate
                item = rnd.choice(["canned_meat", "bandage", "ammo_545x39", "vest_6b2", "bolts",
                                   "mod_scope_pso", "vodka", "key_shed"])
                lim = ITEMS[item][4]
                q = float(rnd.randint(1, lim))
                box.append({"item": item, "quantity": q,
                            "durability": float(rnd.choice([100, 55.5, 3])), "x": float(made % 3),
                            "y": 1.0, "rotation": 0.0, "placement": "other inventory"})
                expected[item] = expected.get(item, 0) + q   # found, not made: counted from here on
                made += 1
                continue
            guns = [l for l in g.bag + box + [v for v in g.slots.values() if v] if ITEMS[l["item"]][0] == "weapon"]
            anything = g.bag + box + [v for v in g.slots.values() if v]
            if op == 0:
                parts = {}
                if rnd.random() < 0.5:
                    parts["scope"] = "mod_scope_pso"
                if rnd.random() < 0.5:
                    parts["magazine"] = "mod_mag_ak_30"
                l = gun(rnd.choice(["ak74", "aa12", "mosin", "pm", "gun_material", "gun_none"]),
                        durability=rnd.choice([100, 55.5, 3]), mods=parts, ammo_q=rnd.choice([0, 7, 90]),
                        x=float(made % 3), placement="other inventory")
                made += 1
                box.append(l)
            elif op in (1, 2) and guns and g.inv_open:
                l = rnd.choice(guns)
                if g.where_is(l):
                    act = rnd.choice(["Scrap", ALL])
                    g.pick(l, act)
                    if rnd.random() < 0.5 and g.where_is(l):
                        g.pick(l, act)
            elif op == 3 and anything and g.inv_open:
                l = rnd.choice(anything)
                if g.where_is(l):
                    g.pick(l)
                    if rnd.random() < 0.6 and g.where_is(l):    # and confirm, now and then a changed stack
                        if ITEMS[l["item"]][0] != "weapon" and l["quantity"] > 1 and rnd.random() < 0.3:
                            l["quantity"] -= 1.0                # one split off and dropped
                            if l["item"] in expected:
                                expected[l["item"]] -= 1.0
                        g.pick(l)
            elif op == 4:
                g.step(rnd.choice([0.25, 1, 3, 12]))
            elif op == 5:
                g.bag_cells = rnd.choice([12, 20, 40, 60])
            elif op == 6 and g.bag:
                l = g.bag.pop(rnd.randrange(len(g.bag)))  # the player drops something
                if l["item"] in expected:
                    expected[l["item"]] -= l["quantity"]
            elif op == 7:
                g.coop_active = rnd.random() < 0.5
                g.coop_host = rnd.random() < 0.5
            elif op == 8 and guns and g.slots["weapon slot 1"] is None:
                l = rnd.choice(guns)
                if g.where_is(l) == "player inventory":
                    g.bag.remove(l)
                    l["placement"] = "weapon slot 1"
                    g.slots["weapon slot 1"] = l
            elif op == 9 and g.inv_open:
                pool = g.bag + box
                if pool:
                    l = rnd.choice(pool)
                    g.drag(l, "other inventory" if any(x is l for x in g.bag) else "player inventory")
            elif op == 10:
                if g.inv_open:
                    g.close_inventory()
                else:
                    g.open_inventory(container=box)
        self.assertEqual(g.code_failures, [], (seed, g.logs[-6:]))
        self.assertEqual(g.floor, [], seed)
        for item, n in expected.items():
            self.assertEqual(held(item), n, (seed, strict, item, g.logs[-6:]))
        # extraction: what is carried or owed is kept (the crate stays behind), and given in the hideout
        carried = {item: held(item, with_box=False) for item in expected}
        g.extract()
        self.assertTrue(all(e.get("raid") is False for e in g.files.get("owed", [])), (seed, g.files))
        g.bag_cells = 100000
        g.step(2)
        for item, n in carried.items():
            self.assertEqual(g.count(item), n, (seed, strict, item, g.logs[-6:]))
        self.assertEqual(g.files.get("owed", []), [], seed)
        self.assertEqual(g.code_failures, [], (seed, g.logs[-6:]))
        return g

    def test_fuzz(self):
        nonguns = 0
        with_parts = 0
        for seed in range(150):
            for strict in (False, True):
                g = self.run_seed(seed, strict)
                nonguns += g.nongun_scraps
                with_parts += g.all_scraps
        self.assertGreater(with_parts, 50)
        self.assertGreater(nonguns, 100)              # 180 measured: the fuzz scraps food, meds, ammo, parts and armor too


if __name__ == "__main__":
    unittest.main()
