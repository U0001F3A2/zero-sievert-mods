"""Taking items out of the shared page: a drag onto the bag, and Take tracked.

In the game (2026-12-27): a shared item dragged to the bag did nothing, and Take tracked said nothing
was needed while the item was marked as tracked, because a scrap box in the personal stash held more
than the tracked upgrade asks for. What is short comes by itself (SsAutoSupply), so the button is for
bringing the tracked amount to the bag.

Run:  python -B -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_mod import Base, TAKE_TRACKED, cell, page_btn, squad_units  # noqa: E402
from test_supply import bag_units, shared_units, track  # noqa: E402

BAG = (388, 576)        # the middle of the game's bag grid (132..644, 224..928)
GEAR = (900, 400)       # a weapon slot


def stack(item, q):
    return {"item": item, "quantity": float(q), "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}


class DragOutTests(Base):
    def test_a_drag_onto_the_bag_takes_the_item(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 30))
        s.run(1.0)
        a.drag_mod(*cell(0, 0), *BAG)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 30)
        self.assertEqual(self.entries(a), [])
        self.assertEqual(a.journal(), [])

    def test_a_guest_drags_out_of_the_hosts_stash(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 30))
        s.settle()
        self.open_shared(g)
        g.drag_mod(*cell(0, 0), *BAG)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 30)
        self.assertEqual(shared_units(host, "bolts"), 0)
        self.assertEqual(squad_units([host, g], "bolts"), 30)

    def test_the_edges_of_the_bag_grid(self):
        for x, y, taken in ((133, 225, True), (643, 927, True), (130, 576, False), (647, 576, False),
                            (388, 221, False), (388, 931, False)):
            with self.subTest(x=x, y=y):
                s, a = self.solo()
                self.deposit(a, a.give("bolts", 30))
                s.run(1.0)
                a.drag_mod(*cell(0, 0), x, y)
                s.settle()
                self.assertEqual(bag_units(a, "bolts"), 30 if taken else 0)
                self.assertEqual(squad_units([a], "bolts"), 30)

    def test_a_drop_elsewhere_leaves_it_and_says_where_to_drop(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 30))
        s.run(1.0)
        a.drag_mod(*cell(0, 0), *GEAR)
        s.settle()
        self.assertEqual(a.bag, [])
        self.assertEqual(len(self.entries(a)), 1)
        self.assertTrue(any("Drop it on your bag" in t for t in a.logs))

    def test_moves_inside_the_shared_stash_still_work(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 30))
        s.run(1.0)
        a.drag_mod(*cell(0, 0), *cell(4, 5))
        s.run(1.0)
        self.assertEqual((self.entries(a)[0]["x"], self.entries(a)[0]["y"]), (4, 5))
        a.drag_mod(*cell(4, 5), *page_btn(2))
        s.run(1.0)
        self.assertEqual(len(a.view(2)), 1)
        self.assertEqual(a.bag, [])

    def test_a_full_bag_keeps_it_shared(self):
        s, a = self.solo(bag_cells=8)
        self.deposit(a, a.give("ak74"))
        s.run(1.0)
        a.give("ak74")
        a.drag_mod(*cell(0, 0), *BAG)
        s.settle()
        self.assertEqual(len(self.entries(a)), 1)
        self.assertEqual(self.entries(a)[0]["hc"], "")
        self.assertEqual(a.units("ak74"), 2)


class TakeTrackedTests(Base):
    def test_it_brings_the_item_when_the_personal_stash_holds_enough(self):
        # the user's case: 1,967 in the personal stash, 137 shared, 338 asked for
        s, a = self.solo()
        a.stack_override["bolts"] = 500
        a.stash[1].append(stack("bolts", 1967))
        self.deposit(a, a.give("bolts", 137))
        track(a, "bolts", 338)
        s.run(3.0)
        self.assertEqual(bag_units(a, "bolts"), 0, "nothing is short: nothing comes by itself")
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 137)
        self.assertEqual(self.entries(a), [])

    def test_no_more_than_the_tracked_amount_however_often_it_is_pressed(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        g.stash[1].append(stack("bolts", 50))
        track(g, "bolts", 12)
        self.open_shared(g)
        for _ in range(3):
            g.click(*TAKE_TRACKED)
            g.click(*TAKE_TRACKED)
            s.settle()
        self.assertEqual(bag_units(g, "bolts"), 12)
        self.assertEqual(shared_units(host, "bolts"), 28)
        self.assertEqual(squad_units([host, g], "bolts"), 90)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()))

    def test_with_a_count_that_lags(self):
        s, a = self.solo()
        a.stash[1].append(stack("bolts", 50))
        self.deposit(a, a.give("bolts", 40))
        s.run(4.0)
        a.count_lag = 1.5
        s.run(4.0)
        track(a, "bolts", 12)
        for _ in range(3):
            a.click(*TAKE_TRACKED)
            s.run(0.5)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 12)

    def test_put_back_and_taken_again_at_once(self):
        s, a = self.solo()
        a.stash[1].append(stack("bolts", 50))
        self.deposit(a, a.give("bolts", 10))
        track(a, "bolts", 12)
        a.click(*TAKE_TRACKED)
        self.assertEqual(bag_units(a, "bolts"), 10)
        a.drop_on(a.bag[0], *cell(0, 0))
        self.assertEqual(bag_units(a, "bolts"), 0)
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 10)

    def test_it_says_when_the_bag_already_holds_it(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 40))
        a.give("bolts", 12)
        track(a, "bolts", 12)
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(shared_units(a, "bolts"), 40)
        self.assertTrue(any("already in your bag" in t for t in a.logs))

    def test_it_says_when_the_bag_is_full(self):
        s, a = self.solo(bag_cells=1)
        a.stash[1].append(stack("bolts", 50))
        self.deposit(a, a.give("bolts", 40))
        track(a, "bolts", 12)
        a.give("bandage", 1)
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(shared_units(a, "bolts"), 40)
        self.assertEqual(a.journal(), [])
        self.assertTrue(any("No room in your bag" in t for t in a.logs))

    def test_a_lost_answer_still_brings_it_once(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        g.stash[1].append(stack("bolts", 50))
        track(g, "bolts", 12)
        self.open_shared(g)
        s.drop_reply_next = 1
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 12)
        self.assertEqual(squad_units([host, g], "bolts"), 90)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()))


    def last(self, m):
        return [t for t in m.logs if "probe:" not in t][-1]

    def test_moved_to_the_personal_stash_and_taken_again_at_once(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 40))
        a.stash[1].append(stack("bolts", 50))
        track(a, "bolts", 12)
        a.click(*TAKE_TRACKED)
        self.assertEqual(bag_units(a, "bolts"), 12)
        a.stash[1].append(a.bag.pop())
        a.click(*TAKE_TRACKED)
        self.assertEqual(bag_units(a, "bolts"), 12)

    def test_with_a_lagging_count_a_deposit_lowers_what_the_bag_holds_by_that_much(self):
        s, a = self.solo()
        a.stack_override["bolts"] = 50
        for c in range(4):
            self.deposit(a, a.give("bolts", 50), c, 0)
        a.stash[1].append(stack("bolts", 100))
        s.run(4.0)
        a.count_lag = 1.5
        s.run(4.0)
        track(a, "bolts", 100)
        a.click(*TAKE_TRACKED)
        self.assertEqual(bag_units(a, "bolts"), 100)
        a.drop_on(a.bag[0], *cell(6, 6))
        a.click(*TAKE_TRACKED)
        self.assertEqual(bag_units(a, "bolts"), 100)

    def test_it_says_when_another_player_holds_the_item(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        g.stash[1].append(stack("bolts", 50))
        track(g, "bolts", 12)
        self.open_shared(g)
        g.g("ss_view")[0][0][8] = "h"
        g.click(*TAKE_TRACKED)
        self.assertIn("Another player is taking that item", self.last(g))


class DropMessages(Base):
    def test_the_panel_stays_while_it_shows_why_a_drop_did_nothing(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 30))
        s.run(1.0)
        a.drag_mod(*cell(0, 0), *GEAR)      # a gear slot: the game's tooltip would hide the panel
        item = stack("ak74", 1)
        a.fire("inventory_item_hover", item, "other")
        a.frame()
        self.assertTrue(a.g("ss_shown_open"), "the message can't be seen")
        for _ in range(130):
            a.fire("inventory_item_hover", item, "other")
            a.frame()
        self.assertFalse(a.g("ss_shown_open"), "the panel hides the tooltip for good")

    def test_a_drop_in_another_mods_window_takes_nothing(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 30))
        s.run(1.0)
        a.mouse = [float(cell(0, 0)[0]), float(cell(0, 0)[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.globals["mods_api5_ui_state"] = {"lock_count": 1.0}
        a.mouse = [float(BAG[0]), float(BAG[1]), True]
        a.frame()
        a.mouse[2] = False
        a.frame()
        a.globals["mods_api5_ui_state"] = {"lock_count": 0.0}
        s.settle()
        self.assertEqual(a.bag, [])
        self.assertEqual(shared_units(a, "bolts"), 30)


class StrictDropMessages(DropMessages):
    STRICT = True


class StrictDragOut(DragOutTests):
    STRICT = True


class StrictTakeTracked(TakeTrackedTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
