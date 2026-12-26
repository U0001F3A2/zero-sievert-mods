"""v1.3: the shared page shows only over an EMPTY stash page, and only beside the hideout stash.

The game's inventory screen takes every press, also one on a mod's panel, so a press on the shared
page used to pick up the personal-stash item drawn under it (in-game log of v1.1.1:
PlayerSetInputLocked and MouseOverModUi don't stop it). With nothing on the stash page under the
panel there is nothing of the game's to pick up. The panel closes as soon as an item is on that
page, and the tab opens it only over an empty page. Trader screens get no panel and no tab.

Run:  python -B -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_mod import Base, TAB, TAKE_TRACKED, cell  # noqa: E402

BAG = (900.0, 400.0)  # a point on the game's bag grid (732..1116, 224..544), off the panel
OLD_KEY = "shared_stash_coop_key"


def bolts(q=5.0):
    return {"item": "bolts", "quantity": float(q), "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}


class InputTests(Base):
    def said(self, m, text):
        return any(text in n for n in m.notices + m.logs)

    # -- the tab opens the panel only over an empty stash page --------------------------------
    def test_the_tab_does_not_open_the_panel_over_a_page_with_items(self):
        s, a = self.solo()
        a.stash[0].append(bolts())
        a.open_stash()
        a.frame()
        a.click(*TAB)
        self.assertFalse(a.g("ss_open_stash"))
        self.assertTrue(self.said(a, "open page 2, then Shared"), a.notices)

    def test_the_hint_names_no_page_when_every_page_holds_something(self):
        s, a = self.solo()
        for p in a.stash:
            p.append(bolts())
        a.open_stash()
        a.frame()
        a.click(*TAB)
        self.assertFalse(a.g("ss_open_stash"))
        self.assertTrue(self.said(a, "empty one of your stash pages first"), a.notices)

    def test_the_tab_opens_the_panel_over_an_empty_page(self):
        s, a = self.solo()
        a.stash[0].append(bolts())
        a.stash_page = 1
        self.open_shared(a)
        a.drop_on(a.give("bandage", 2), *cell(3, 3), src=BAG)
        s.run(1.0)
        self.assertEqual(len(a.view(0)), 1)

    def test_a_press_where_the_closed_panel_would_be_is_not_ours(self):
        # the page holds an item: the panel stays shut, and a press on that item is the game's alone
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 1, 1)
        s.run(1.0)
        a.click(*TAB)  # close
        a.stash[0].append(bolts())
        a.click(*TAB)  # refused: page 1 holds the bolts
        self.assertFalse(a.g("ss_open_stash"))
        a.click(*cell(1, 1))
        s.run(1.0)
        self.assertEqual(len(self.entries(a)), 1, "a press on the stash item took a shared item")
        self.assertEqual(a.bag, [])
        self.assertEqual(a.over_mod_ui, 0)

    # -- the panel closes as soon as an item is on the page under it ---------------------------
    def test_an_item_landing_on_the_page_under_the_panel_closes_it(self):
        # e.g. a shift-click from the bag puts the item on the shown stash page, under the panel
        s, a = self.solo()
        self.open_shared(a)
        a.stash[0].append(bolts())
        a.mouse = [cell(0, 0)[0], cell(0, 0)[1], False]
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        self.assertEqual(a.over_mod_ui, 0, "the closed panel still claims the pointer")
        self.assertTrue(self.said(a, "it shows only over an empty stash page"), a.notices)

    def test_a_stash_item_under_the_pointer_closes_the_panel(self):
        # the game reports the pointer over a personal-stash item: there is one under the panel
        s, a = self.solo()
        self.open_shared(a)
        a.fire("inventory_item_hover", bolts(), "stash")
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))

    def test_turning_to_a_page_with_items_closes_the_panel(self):
        s, a = self.solo()
        a.stash[1].append(bolts())
        self.open_shared(a)
        a.stash_page = 1
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.stash_page = 2
        a.frame()
        a.click(*TAB)
        self.assertTrue(a.g("ss_open_stash"), "an empty page 3 did not take the panel")

    def test_no_panel_while_the_page_is_not_known(self):
        # no stash_page_draw lately: the panel is not drawn and takes no press, but stays chosen
        s, a = self.solo()
        self.open_shared(a)
        a.page_draw = False
        for _ in range(4):
            a.frame()
        a.mouse = [cell(2, 2)[0], cell(2, 2)[1], False]
        a.frame()
        self.assertEqual(a.over_mod_ui, 0)
        self.assertTrue(a.g("ss_open_stash"))
        a.page_draw = True
        a.frame()
        a.frame()
        self.assertEqual(a.over_mod_ui, 2)

    def test_the_closed_panel_comes_back_only_through_the_tab(self):
        s, a = self.solo()
        self.open_shared(a)
        loot = bolts()
        a.stash[0].append(loot)
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.stash[0].remove(loot)
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.click(*TAB)
        self.assertTrue(a.g("ss_open_stash"))

    # -- the drag and drop that remains --------------------------------------------------------
    def test_a_drop_from_the_bag_on_the_panel_is_put_in(self):
        s, a = self.solo()
        self.open_shared(a)
        loot = a.give("bandage", 1)
        a.mouse = [BAG[0], BAG[1], False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.drag = {"loot": loot, "from": "player inventory"}
        a.mouse = [cell(2, 2)[0], cell(2, 2)[1], True]
        a.frame()
        a.drag = None
        a.mouse[2] = False
        a.frame()
        a.drop_on(a.give("bandage", 1), *cell(4, 4), src=BAG)
        s.run(1.0)
        self.assertEqual(len(a.view(0)), 1)

    def test_an_ordinary_game_drag_is_left_alone(self):
        # a drag from the bag to the bag: the screen must not count as the panel
        s, a = self.solo()
        self.open_shared(a)
        loot = a.give("bandage", 1)
        a.mouse = [BAG[0], BAG[1], False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.drag = {"loot": loot, "from": "player inventory"}
        a.mouse = [BAG[0] + 64, BAG[1], True]
        a.frame()
        a.frame()
        self.assertFalse(a.over_mod_ui_recent)
        a.mouse[2] = False
        a.frame()
        self.assertFalse(a.over_mod_ui_recent)
        a.drag = None
        a.frame()

    def test_a_press_on_the_panel_is_logged_with_its_stash_page(self):
        s, a = self.solo()
        a.stash_page = 2
        self.open_shared(a)
        a.click(*cell(5, 5))
        self.assertTrue(any("probe: left press on the panel" in x and "(stash page 3)" in x for x in a.logs), a.logs)

    def test_the_input_is_never_held(self):
        s, a = self.solo()
        self.open_shared(a)
        a.mouse = [cell(3, 3)[0], cell(3, 3)[1], False]
        a.frame()
        a.click(*cell(3, 3))
        self.assertFalse(a.input_locked)

    # -- trader screens: nothing of ours over the stock ----------------------------------------
    def test_no_tab_and_no_panel_on_a_trader_screen(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 0, 0)
        s.run(1.0)
        a.close_inventory()
        a.frame()
        a.open_trader()
        a.frame()
        a.mouse = [TAB[0], TAB[1], False]
        a.frame()
        self.assertEqual(a.over_mod_ui, 0)
        a.click(*TAB)
        a.click(*cell(0, 0))
        s.run(1.0)
        self.assertFalse(a.g("ss_vis"))
        self.assertEqual(a.bag, [])
        self.assertEqual(len(self.entries(a)), 1)
        # a drop where the tab would be is not taken
        loot = a.give("bandage", 1)
        a.fire("item_dropped_on_mod_ui", loot, "player inventory", float(TAB[0]), float(TAB[1]))
        s.run(1.0)
        self.assertIn(loot, a.bag)
        self.assertEqual(len(self.entries(a)), 1)

    # -- v1.2.0's key ---------------------------------------------------------------------------
    def test_the_old_key_is_a_known_item(self):
        s, a = self.solo()
        self.assertIn(OLD_KEY, a.created_items)

    def test_the_old_key_leaves_the_bag_in_the_hideout(self):
        s, a = self.solo()
        key = a.give(OLD_KEY, 1)
        keep = a.give("bandage", 2)
        a.open_stash()
        a.fire("enter_hub")
        s.run(2.0)
        self.assertIn(key, a.bag, "the key went while the inventory screen was open")
        a.close_inventory()
        s.run(1.0)
        self.assertEqual([l["item"] for l in a.bag], ["bandage"])
        self.assertIs(a.bag[0], keep)
        self.assertTrue(any("removed the old shared stash key" in x for x in a.logs), a.logs)

    def test_no_old_key_nothing_removed(self):
        s, a = self.solo()
        keep = a.give("bandage", 2)
        a.fire("enter_hub")
        s.run(2.0)
        self.assertEqual(a.bag, [keep])

    # -- after Codex's review of v1.3 -----------------------------------------------------------
    def test_a_press_made_before_the_page_went_unknown_does_nothing(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 1, 1)
        s.run(1.0)
        a.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()  # pressed on the shared bandage
        a.page_draw = False
        for _ in range(4):
            a.frame()
        a.mouse[2] = False
        a.frame()  # let go while the page is not known
        s.run(1.0)
        self.assertEqual(a.bag, [], "a release on a panel not shown took the item")
        self.assertEqual(len(self.entries(a)), 1)

    def test_a_drop_on_a_panel_not_shown_is_not_put_in(self):
        s, a = self.solo()
        self.open_shared(a)
        a.page_draw = False
        for _ in range(4):
            a.frame()
        loot = a.give("bandage", 1)
        a.click(*BAG)  # the drag begins on the bag, as the game's own drags do
        a.fire("item_dropped_on_mod_ui", loot, "player inventory", float(cell(3, 3)[0]), float(cell(3, 3)[1]))
        s.run(1.0)
        self.assertIn(loot, a.bag)
        self.assertEqual(self.entries(a), [])

    def test_a_game_drag_begun_on_the_panel_cancels_our_press_and_closes_it(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 1, 1)
        s.run(1.0)
        a.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.drag = {"loot": bolts(), "from": "other inventory"}  # the game lifted something after all
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.mouse[2] = False
        a.frame()
        a.drag = None
        a.frame()
        s.run(1.0)
        self.assertEqual(a.bag, [])
        self.assertEqual(len(self.entries(a)), 1)

    def test_the_sort_button_stays_the_games(self):
        s, a = self.solo()
        self.open_shared(a)
        a.mouse = [1700.0, 180.0, False]
        a.frame()
        self.assertEqual(a.over_mod_ui, 0, "the panel claims the stash's Sort button")
        a.click(1700, 180)
        self.assertFalse(a.g("ss_open_stash"), "the panel stays over the sort menu")

    def test_the_old_key_cannot_go_in(self):
        s, a = self.solo()
        key = {"item": OLD_KEY, "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        a.stash[1].append(key)
        a.open_stash()
        a.frame()
        a.fire("item_action", key, "shared_stash_coop.put")
        s.run(1.0)
        self.assertIn(key, a.stash[1])
        self.assertEqual(self.entries(a), [])
        self.assertTrue(self.said(a, "old shared stash key can't go in"), a.notices)

    def test_with_the_game_drawing_the_page_after_the_mod_no_item_is_pressed_through(self):
        # the docs don't fix the order of stash_page_draw and draw_gui in a frame
        s, a = self.solo()
        a.page_draw_late = True
        a.stash[1].append(bolts())
        self.open_shared(a)
        a.stash_page = 1  # the game shows a page with an item (a key, a pad: no press seen)
        a.mouse = [float(cell(0, 0)[0]), float(cell(0, 0)[1]), False]
        a.frame()  # the pointer is over the bolts: the game says so (inventory_item_hover)
        self.assertEqual(a.over_mod_ui, 0)
        self.assertFalse(a.g("ss_open_stash"))
    def test_an_old_key_on_a_stash_page_is_pointed_out(self):
        s, a = self.solo()
        a.stash[2].append({"item": OLD_KEY, "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0})
        a.fire("enter_hub")
        s.run(2.0)
        self.assertTrue(any("old shared stash key is on stash page 3" in n for n in a.notices), a.notices)
        self.assertEqual(len(a.stash[2]), 1)

    def test_the_old_key_hint_is_shown_even_right_after_the_panel_closes(self):
        # Codex v1.3.1 #3: the hint went to the panel (still marked shown) and was never drawn
        s, a = self.solo()
        a.stash[2].append({"item": OLD_KEY, "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0})
        a.fire("enter_hub")
        self.open_shared(a)
        a.close_inventory()
        # the hideout check runs on the game's timer, which can come before the next draw: the
        # panel is then still marked as shown
        a.env.call(a.env.globals["SsDropOldKey"])
        s.run(2.0)
        self.assertTrue(any("old shared stash key is on stash page 3" in n for n in a.notices), a.notices)

    def test_a_header_press_made_before_the_page_went_unknown_does_nothing(self):
        # Codex v1.3.1 #1: Take tracked held, the page unknown for a while, back for one held
        # frame, then let go
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 10))
        s.run(1.0)
        a.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 4.0}]
        a.mouse = [float(TAKE_TRACKED[0]), float(TAKE_TRACKED[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()  # pressed on Take tracked
        a.page_draw = False
        for _ in range(4):
            a.frame()
        a.page_draw = True
        a.frame()
        a.mouse[2] = False
        a.frame()
        self.assertEqual([l for l in a.bag if l["item"] == "bolts"], [], "a press from before the page went unknown took items")

    def test_the_corner_left_open_around_sort_is_not_ours(self):
        # Codex v1.3.1 #2: the unpainted corner around the Sort button took drops and the pointer
        s, a = self.solo()
        self.open_shared(a)
        for x, y in ((1678, 180), (1700, 202), (1722, 180), (1690, 165)):
            a.mouse = [float(x), float(y), False]
            a.frame()
            self.assertEqual(a.over_mod_ui, 0, (x, y))
            loot = a.give("bandage", 1)
            a.click(*BAG)
            a.fire("item_dropped_on_mod_ui", loot, "player inventory", float(x), float(y))
            s.run(1.0)
            self.assertEqual(self.entries(a), [], (x, y))
            a.bag.clear()
        for x, y in ((1670, 180), (1700, 206)):  # just outside the corner: drawn, and ours
            a.mouse = [float(x), float(y), False]
            a.frame()
            self.assertNotEqual(a.over_mod_ui, 0, (x, y))

    def test_a_press_on_a_panel_stepped_aside_for_a_tooltip_does_nothing(self):
        # Codex v1.3.1 #4: from a bag item's tooltip straight onto a shared item, pressed on the
        # first frame back: the panel was not drawn in the frame before
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 1, 1)
        s.run(1.0)
        a.frame()
        bag_item = a.give("bolts", 1)
        a.mouse = [float(BAG[0]), float(BAG[1]), False]
        a.fire("inventory_item_hover", bag_item, "player inventory")
        a.frame()  # the panel steps aside for the tooltip
        a.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), True]
        a.frame()
        a.mouse[2] = False
        a.frame()
        s.run(1.0)
        self.assertEqual([l for l in a.bag if l["item"] == "bandage"], [], "a press on a panel not drawn took the item")

    def test_the_load_line_names_the_version(self):
        import re, zsmock
        meta = open(zsmock.MOD_DIR + "/meta.ini", encoding="utf-8").read()
        version = re.search(r'^version="([^"]+)"', meta, re.M)[1]
        s, a = self.solo()
        self.assertTrue(any(x.endswith("loaded " + version) for x in a.logs), a.logs[:3])

class NoShortCircuitInput(InputTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
