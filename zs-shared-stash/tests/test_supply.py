"""Using the shared stash for crafts, base building, trading and quests (v1.1).

The game's bench, build site, traders and quests read only the player's own bag and stash, so the
mod brings what is needed to the bag: only the shortfall, by itself when a craft or base module is
tracked, a whole page for selling, and a tooltip line on every item.

Run:  python -B -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_mod import Base, TAB, TAKE_TRACKED, cell, page_btn, squad_units  # noqa: E402
from zsmock import Session  # noqa: E402


def bag_units(m, item):
    return sum(l["quantity"] for l in m.bag if l["item"] == item)


def shared_units(m, item):
    return sum(e["loot"]["quantity"] for e in m.ledger_entries() if e["loot"]["item"] == item)


CRAFT = "craft"
QUEST = "quest"


def track(m, item, need, kind=CRAFT):
    t = {"kind": kind, "need": float(need)}
    if kind == CRAFT:
        t["makes"] = "kitchen_kit"
    else:
        t["quest"] = "q1"
    m.tracked[item] = [t]


class SupplyTests(Base):
    # -- Take tracked: only what is missing ------------------------------------------------
    def test_take_tracked_takes_only_the_shortfall(self):
        s, a = self.solo()
        for c, q in ((0, 30), (2, 30)):
            self.deposit(a, a.give("bolts", q), c, 0)
        s.run(1.0)
        track(a, "bolts", 40)
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 40)
        self.assertEqual(shared_units(a, "bolts"), 20)
        self.assertTrue(all(e["hc"] == "" for e in a.ledger_entries()))
        self.assertEqual(a.units("bolts"), 60)

    def test_the_button_counts_what_the_bag_already_has(self):
        # not the 2 in the personal stash (v1.3.5)
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        g.give("bolts", 3)
        # on stash page 2: the shared page shows over the empty page 1 (v1.3)
        g.stash[1].append({"item": "bolts", "quantity": 2.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0})
        track(g, "bolts", 12)
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 3 + 9)
        self.assertEqual(shared_units(host, "bolts"), 31)
        self.assertEqual(squad_units([host, g], "bolts"), 45)

    def test_rest_of_a_partly_taken_stack_stays_free_for_others(self):
        s, host, (g1, g2) = self.coop(n_guests=2)
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        track(g1, "bolts", 5)
        self.open_shared(g1)
        g1.click(*TAKE_TRACKED)
        s.settle()
        e = host.ledger_entries()
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]["loot"]["quantity"], 35)
        self.assertEqual(e[0]["hc"], "")
        # the other guest takes the rest by hand
        self.open_shared(g2)
        v = g2.view(0)[0]
        g2.click(*cell(int(v[4]), int(v[5])))
        s.settle()
        self.assertEqual(bag_units(g2, "bolts"), 35)
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g1, g2], "bolts"), 40)

    def test_two_presses_on_one_big_stack_take_the_need_once(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        track(g, "bolts", 5)
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 35)

    def test_partial_take_survives_a_crash_before_the_answer(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        track(g, "bolts", 6)
        s.drop_reply_next = 1
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.run(0.5)
        g.save()  # the withdrawal of 6 is in the journal, the answer was lost
        g.crash()
        s.join(g)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 6)
        self.assertEqual(shared_units(host, "bolts"), 34)
        self.assertEqual(squad_units([host, g], "bolts"), 40)

    def test_full_bag_takes_what_fits_and_leaves_the_rest_shared(self):
        s, host, (g,) = self.coop()
        host.stack_override["bolts"] = 100
        g.stack_override["bolts"] = 10
        self.deposit(host, host.give("bolts", 50))
        s.settle()
        g.bag_cells = 2  # room for two stacks of 10
        track(g, "bolts", 30)
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 20)
        self.assertEqual(shared_units(host, "bolts"), 30)
        self.assertEqual(squad_units([host, g], "bolts"), 50)

    # -- Track at the bench or build site brings the materials ------------------------------
    def test_tracking_a_craft_brings_what_it_needs(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        self.deposit(host, host.give("bandage", 10), 2, 0)
        s.settle()
        s.run(2.0)  # g has read the shared stash
        g.give("bolts", 2)
        track(g, "bolts", 12)  # the player presses Track (no inventory screen open)
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 12)
        self.assertEqual(shared_units(host, "bolts"), 10)
        self.assertEqual(shared_units(host, "bandage"), 10)
        s.run(10.0)  # nothing more while the need stays the same
        self.assertEqual(bag_units(g, "bolts"), 12)
        track(g, "bolts", 15)  # the next level needs more
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 15)
        self.assertEqual(squad_units([host, g], "bolts"), 22)

    def test_what_was_tracked_before_joining_is_brought_on_joining(self):
        s = Session()
        host = self.mk("Host", s)
        g = self.mk("G1", s)
        track(g, "bolts", 12)
        s.run(1.0)
        s.start(host, [g])
        s.run(2.0)
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 12)
        self.assertEqual(shared_units(host, "bolts"), 8)
    def test_quest_needs_are_brought_too(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        s.run(2.0)
        track(g, "bolts", 12, kind=QUEST)
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 12)
        self.assertEqual(shared_units(host, "bolts"), 8)

    def test_a_tracking_kind_the_docs_do_not_list_is_brought_too(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        g.tracked["bolts"] = [{"kind": "base", "need": 4.0}]
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 4)

    def test_tracking_first_then_sharing_the_material_brings_it(self):
        # in the game: Track on the Scavenger module's build site (it needs bread), then bread is
        # put in the shared stash: it comes to the bag
        s, a = self.solo()
        track(a, "bandage", 3)
        s.run(2.0)
        self.deposit(a, a.give("bandage", 1), 0, 0)
        a.close_inventory()
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(a, "bandage"), 1)
        self.deposit(a, a.give("bandage", 1), 2, 0)  # a second one (the first is back in the bag)
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(a, "bandage"), 2)
        self.assertEqual(shared_units(a, "bandage"), 0)

    def test_a_teammates_deposit_after_tracking_is_brought(self):
        s, host, (g,) = self.coop()
        track(g, "bolts", 9)
        s.run(2.0)
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 9)
        self.assertEqual(shared_units(host, "bolts"), 11)

    def test_untracked_items_stay_shared(self):
        s, host, (g,) = self.coop()
        track(g, "bolts", 9)
        self.deposit(host, host.give("bandage", 5))
        s.settle()
        s.run(5.0)
        self.assertEqual(bag_units(g, "bandage"), 0)
        self.assertEqual(shared_units(host, "bandage"), 5)

    def test_full_bag_asks_nothing_until_there_is_room(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        sent = []
        real = s.call

        def spy(m, name, args, cb):
            if m is g and args is not None:
                sent.append(args.get("k"))
            return real(m, name, args, cb)

        s.call = spy
        g.bag_cells = 0
        track(g, "bolts", 5)
        s.run(10.0)
        self.assertNotIn("take", sent)
        g.bag_cells = 88
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(sent.count("take"), 1)
    def test_no_automatic_take_in_a_raid(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        s.run(2.0)
        g.in_hub = False
        track(g, "bolts", 12)
        s.run(5.0)
        self.assertEqual(bag_units(g, "bolts"), 0)
        self.assertEqual(shared_units(host, "bolts"), 20)

    def test_two_players_tracking_the_same_item_never_take_more_than_there_is(self):
        s, host, (g1, g2) = self.coop(n_guests=2)
        self.deposit(host, host.give("bolts", 10))
        s.settle()
        s.run(2.0)
        track(g1, "bolts", 8)
        track(g2, "bolts", 8)
        s.run(3.0)
        s.settle()
        self.assertGreaterEqual(bag_units(g1, "bolts") + bag_units(g2, "bolts"), 8)
        self.assertEqual(bag_units(g1, "bolts") + bag_units(g2, "bolts") + shared_units(host, "bolts"), 10)
        self.assertEqual(squad_units([host, g1, g2], "bolts"), 10)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()))

    # -- trading: a whole page to the bag ---------------------------------------------------
    def test_stash_screen_button_still_takes_only_tracked(self):
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 20))
        self.deposit(a, a.give("bandage", 4), 2, 0)
        s.run(1.0)
        a.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(a.bag, [])

    # -- tooltips ---------------------------------------------------------------------------
    def test_tooltip_says_how_many_are_shared(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        self.deposit(host, host.give("bolts", 7), 2, 0)
        s.settle()
        lines = g.tooltip_lines(g.give("bolts", 1))
        self.assertIn("In shared stash: 27", lines)
        self.assertEqual(g.tooltip_lines(g.give("bandage", 1)), [])

    # -- Codex review of v1.1 -------------------------------------------------------------
    def test_exact_fit_tracked_take_stays_capped_after_a_host_rollback(self):
        # C1: the take asked for a whole stack of 5; the host rolls back to 40 before it hears
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        host.save()
        track(host, "bolts", 35)
        host.click(*TAKE_TRACKED)
        s.settle()
        host.tracked.clear()
        self.assertEqual(shared_units(host, "bolts"), 5)
        track(g, "bolts", 5)
        s.drop_request_next = 1
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.run(0.5)
        host.crash()  # back to 40 shared
        s.run(1.0)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 35)

    def test_tracked_take_of_an_entry_that_became_another_item_takes_nothing(self):
        # C2: after a host rollback the entry id holds bandages, not the bolts that were tracked
        s, host, (g,) = self.coop()
        host.save()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        track(g, "bolts", 3)
        s.drop_request_next = 1
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.run(0.5)
        host.crash()  # the bolts were never deposited
        self.deposit(host, host.give("bandage", 5))
        s.run(1.0)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(bag_units(g, "bandage"), 0)
        self.assertEqual(shared_units(host, "bandage"), 5)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()))

    def test_take_answered_late_by_another_host_brings_only_what_is_still_needed(self):
        # C3: host A holds 5 for g (answer lost); g gets 6 from host B; back with A, nothing more
        s = Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(a, [g])
        s.run(2.0)
        self.deposit(a, a.give("bolts", 20))
        s.settle()
        s.run(2.0)
        track(g, "bolts", 5)
        s.drop_reply_next = 1
        s.run(1.5)  # the automatic take is held on A, its answer lost
        s.end()
        s.run(1.0)
        s.start(b, [g])
        s.run(2.0)
        self.deposit(b, b.give("bolts", 20))
        s.settle()
        s.run(2.0)
        track(g, "bolts", 6)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 6)
        s.end()
        s.run(1.0)
        s.start(a, [g])
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 6)
        self.assertEqual(shared_units(a, "bolts"), 20)
        self.assertTrue(all(e["hc"] == "" for e in a.ledger_entries()))

    def test_another_save_gets_only_its_own_need(self):
        # C4: what one save saw does not decide for another: the new character's own need only
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        track(g, "bolts", 4)
        s.run(2.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 4)
        g.to_menu()
        s.run(1.0)
        track(g, "bolts", 6)
        g.load_save(({}, [], [[] for _ in range(3)]))  # another character, tracking 6
        s.join(g)
        s.run(5.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 6)
        self.assertEqual(shared_units(host, "bolts"), 10)
    def test_need_that_rises_while_a_take_waits_is_still_brought(self):
        # C5: the rise from 5 to 8 happens while the stack is held for the first take
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        s.run(2.0)
        track(g, "bolts", 5)
        s.drop_reply_next = 1
        s.run(1.5)
        track(g, "bolts", 8)
        s.run(1.5)
        s.settle(60)
        s.run(3.0)
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 8)
        self.assertEqual(shared_units(host, "bolts"), 32)

    def test_client_only_fields_are_not_sent_to_the_host(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 40))
        s.settle()
        sent = []
        real = s.call

        def spy(m, name, args, cb):
            if m is g and args is not None:
                sent.append(list(args.keys()))
            return real(m, name, args, cb)

        s.call = spy
        track(g, "bolts", 5)
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        takes = [k for k in sent if "u" in k and "t" not in k and "loot" not in k and "page" not in k]
        self.assertTrue(takes)
        for k in takes:
            self.assertFalse({"n", "it", "tk"} & set(k), k)

    # -- Codex review of v1.1, round 2 ------------------------------------------------------
    def test_need_cut_short_by_a_full_journal_is_finished_later(self):
        # R2-1: one free slot when the need is asked for: the rest follows, not dropped
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 3), 0, 0)
        self.deposit(host, host.give("bolts", 3), 2, 0)
        s.settle()
        s.run(2.0)
        g.bag_cells = 200
        g.open_stash()
        g.frame()
        s.latency = 3.0
        for _ in range(64):
            g.fire("item_action", g.give("bandage", 1), "shared_stash_coop.put")
        g.close_inventory()
        self.assertEqual(len(g.journal()), 64)
        track(g, "bolts", 6)
        s.run(9.0)  # one deposit answered: one slot free for a while
        s.latency = 0.1
        s.settle(300)
        s.run(3.0)
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 6)
        self.assertEqual(shared_units(host, "bolts"), 0)

    def test_putting_in_an_item_you_still_track_brings_it_back(self):
        # R2-2 under the v1.1 rule: what you track comes to you, so putting it in does not stick
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 5))
        s.settle()
        s.run(2.0)
        s.latency = 2.0
        self.open_shared(g)
        v = g.view(0)[0]
        g.click(*cell(int(v[4]), int(v[5])))  # taken by hand
        track(g, "bolts", 5)  # tracked while that withdrawal waits
        s.run(1.5)
        s.latency = 0.1
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        g.close_inventory()
        s.run(2.0)
        self.deposit(g, [l for l in g.bag if l["item"] == "bolts"][0])
        s.settle()
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 0)
        g.tracked.clear()  # untracked: it stays shared
        self.deposit(g, [l for l in g.bag if l["item"] == "bolts"][0])
        s.settle()
        s.run(3.0)
        s.settle()
        self.assertEqual(shared_units(host, "bolts"), 5)
    def test_after_a_host_change_only_the_need_is_brought(self):
        # R2-3: host migration (a mod's game mode): the new host's stash serves the need once;
        # the old host's late answer adds nothing beyond it
        s = Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        g = self.mk("G", s)
        s.run(1.0)
        self.deposit(b, b.give("bolts", 30))  # B's own stash, before the session
        s.run(1.0)
        s.start(a, [b, g])
        s.run(2.0)
        self.deposit(a, a.give("bolts", 20))
        s.settle()
        s.run(2.0)
        track(g, "bolts", 5)
        s.drop_reply_next = 1
        s.run(1.5)  # held on A for g, answer lost
        track(g, "bolts", 8)
        s.run(1.5)
        s.migrate(b)
        s.run(5.0)
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 8)
        self.assertEqual(shared_units(b, "bolts"), 22)
    def test_fractional_need_never_duplicates(self):
        # R2-4: a cap of 0.5 must not add 1 and report 0.5 (refused) and release the hold
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        g.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 5.0}, {"kind": "quest", "quest": "q", "need": 0.5}]
        s.latency = 1.0
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.run(0.5)
        g.tracked["bolts"] = [{"kind": "quest", "quest": "q", "need": 0.5}]  # the craft is untracked
        s.latency = 0.1
        s.settle(60)
        s.end()
        s.run(1.0)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(squad_units([host, g], "bolts"), 20)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()))

    # -- Codex review of v1.1, round 3 ------------------------------------------------------
    def spy_calls(self, s, who):
        sent = []
        real = s.call

        def spy(m, name, args, cb):
            if m is who and args is not None:
                sent.append(dict(args))
            return real(m, name, args, cb)

        s.call = spy
        return sent

    def test_a_refused_deposit_on_its_way_back_counts_as_held(self):
        # R3-1: the 5 coming back from a refused deposit must not be taken again from the stash
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 15))
        s.settle()
        g.give("bolts", 5)
        track(g, "bolts", 5)  # already held: nothing to take
        s.run(3.0)
        host.unknown_items.add("bolts")  # the host refuses the next deposit of bolts
        self.deposit(g, [l for l in g.bag if l["item"] == "bolts"][0], 4, 4)
        g.bag_cells = 0  # the refused 5 can't come back yet
        g.close_inventory()
        s.run(4.0)
        g.bag_cells = 88
        s.run(12.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 15)

    def test_the_loser_of_a_race_gets_its_share_next(self):
        # R3-2: both ask at once, one is refused (busy): it asks again and gets its 5
        s, host, (g1, g2) = self.coop(n_guests=2)
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        s.run(2.0)
        track(g1, "bolts", 5)
        track(g2, "bolts", 5)
        s.run(12.0)
        s.settle()
        self.assertEqual((bag_units(g1, "bolts"), bag_units(g2, "bolts")), (5, 5))
        self.assertEqual(shared_units(host, "bolts"), 10)

    def test_a_change_between_two_looks_is_still_seen(self):
        # R3-3: delivered, then put back before the next look: what is tracked comes back
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        track(g, "bolts", 5)
        for _ in range(40):
            s.run(0.1)
            if bag_units(g, "bolts") == 5:
                break
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.deposit(g, [l for l in g.bag if l["item"] == "bolts"][0], 4, 4)
        g.close_inventory()
        s.run(5.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 15)

    def test_a_bag_that_fills_up_stops_further_takes(self):
        # R3-4: one free cell, eight stacks of 5, need 40: no string of refused takes
        s, host, (g,) = self.coop()
        for c in range(8):
            self.deposit(host, host.give("bandage", 5), c, 0)
        s.settle()
        sent = self.spy_calls(s, g)
        g.bag_cells = 1
        track(g, "bandage", 40)
        s.run(15.0)
        s.settle()
        self.assertEqual(bag_units(g, "bandage"), 5)
        refused = [a for a in sent if a.get("k") == "done" and a.get("q") == 0]
        self.assertLessEqual(len(refused), 1)
        g.bag_cells = 88
        s.run(20.0)
        s.settle()
        self.assertEqual(bag_units(g, "bandage"), 40)

    def test_a_bag_that_refuses_is_asked_again_only_now_and_then(self):
        # R3-5: InventoryHasSpace says yes (room in a stack), InventoryAdd says no (simulator: a
        # new stack): at most one try per 10 seconds
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 20))
        s.settle()
        g.bag_cells = 2
        g.give("bolts", 1)
        g.give("bandage", 1)
        sent = self.spy_calls(s, g)
        track(g, "bolts", 5)
        s.latency = 0.35
        s.run(14.0)
        s.latency = 0.1
        s.settle()
        takes = [a for a in sent if a.get("k") == "take"]
        self.assertLessEqual(len(takes), 2)
        self.assertEqual(shared_units(host, "bolts"), 20)

    def test_a_stash_of_single_items_is_looked_at_in_time(self):
        # R3 performance: 440 one-unit stacks of the tracked item, need 65
        s, host, (g,) = self.coop()
        self.fill(host, item="bolts")
        s.settle()
        self.assertEqual(len(host.ledger_entries()), 440)
        track(g, "bolts", 65)
        for _ in range(60):  # at most 8 transfers a look: about 20 s for 65 single items
            s.run(1.0)
            if bag_units(g, "bolts") >= 65:
                break
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 65)

    # -- Codex review of v1.1, round 4 ------------------------------------------------------
    def test_takes_never_sent_to_a_host_that_left_are_dropped(self):
        # R4-1: automatic takes queued for host A, A's session ends before they are sent: they
        # must not fill the journal (they would block every transfer)
        s = Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(a, [g])
        s.run(2.0)
        self.fill(a, item="bolts")
        s.settle(200)
        s.latency = 2.0
        track(g, "bolts", 40)
        s.run(1.2)  # the first takes are queued
        s.end()
        s.latency = 0.1
        s.run(1.0)
        s.start(b, [g])
        s.run(3.0)
        s.settle(60)
        a_lid = a.g("ss_own_lid")
        left = [r for r in g.journal() if r.get("lid") == a_lid]
        self.assertLessEqual(len(left), 1)
        # back with A after untracking: no string of take / done(0)
        g.tracked.clear()
        sent = self.spy_calls(s, g)
        s.end()
        s.run(1.0)
        s.start(a, [g])
        s.settle(60)
        self.assertLessEqual(len([x for x in sent if x.get("k") == "take"]), 1)
        self.assertEqual(squad_units([a, b, g], "bolts"), 440)

    def test_two_items_do_not_book_the_same_bag_cells(self):
        # R4-2: eight free cells, need 40 bandages and 400 bolts: at most one refused take
        s, host, (g,) = self.coop()
        for c in range(8):
            self.deposit(host, host.give("bandage", 5), c, 0)
            self.deposit(host, host.give("bolts", 50), c, 1)
        s.settle()
        sent = self.spy_calls(s, g)
        g.bag_cells = 8
        g.tracked["bandage"] = [{"kind": "craft", "makes": "x", "need": 40.0}]
        g.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 400.0}]
        s.run(15.0)
        s.settle()
        refused = [x for x in sent if x.get("k") == "done" and x.get("q") == 0]
        self.assertLessEqual(len(refused), 1)
        self.assertEqual(len(g.bag), 8)

    def test_a_deposit_waiting_for_another_host_does_not_block_supply_here(self):
        # R4-3: A accepted 5 bolts but its answer was lost; with host B the need is still served
        s = Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        g = self.mk("G", s)
        s.run(1.0)
        self.deposit(b, b.give("bolts", 20))
        s.run(1.0)
        s.start(a, [g])
        s.run(2.0)
        s.drop_reply_next = 1
        self.deposit(g, g.give("bolts", 5))
        g.close_inventory()
        s.run(0.5)
        s.end()
        s.run(1.0)
        s.start(b, [g])
        s.run(2.0)
        track(g, "bolts", 5)
        s.run(5.0)
        s.settle(60)
        self.assertEqual(bag_units(g, "bolts"), 5)

    def test_a_refusal_stops_the_rest_of_the_batch(self):
        # R4-4: InventoryHasSpace says 49 fit (room in a stack), InventoryAdd refuses (simulator:
        # a new stack): one refused take, not a batch of them
        s, a = self.solo()
        a.open_stash()
        a.frame()
        for _ in range(49):
            a.fire("item_action", a.give("bolts", 1), "shared_stash_coop.put")
        a.close_inventory()
        s.settle()
        a.bag_cells = 1
        a.give("bolts", 1)
        sent = self.spy_calls(s, a)
        track(a, "bolts", 50)
        s.run(11.0)
        takes = [x for x in sent if x.get("k") == "take"]
        self.assertLessEqual(len(takes), 3)

    def test_a_count_that_lags_does_not_bring_twice(self):
        # R4-5: two stacks asked for need 10, the need drops to 5 before they arrive; counts lag
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 5), 0, 0)
        self.deposit(host, host.give("bolts", 5), 2, 0)
        s.settle()
        g.count_lag = 0.3
        s.latency = 0.5
        track(g, "bolts", 10)
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        s.run(0.3)
        track(g, "bolts", 5)
        s.latency = 0.1
        s.settle()
        s.run(3.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)

    def test_a_refund_with_a_lagging_count_is_not_taken_again(self):
        # R4-5b: the refused 5 come back, the count does not show them yet when supply looks
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("bolts", 15))
        s.settle()
        g.give("bolts", 5)
        track(g, "bolts", 5)
        s.run(3.0)
        g.count_lag = 0.6
        host.unknown_items.add("bolts")
        self.deposit(g, [l for l in g.bag if l["item"] == "bolts"][0], 4, 4)
        g.bag_cells = 0
        g.close_inventory()
        s.run(4.0)
        g.bag_cells = 88
        s.run(12.0)
        s.settle()
        self.assertEqual(bag_units(g, "bolts"), 5)
        self.assertEqual(shared_units(host, "bolts"), 15)

    # -- Codex review of v1.1, round 5 ------------------------------------------------------
    def test_a_restored_unsent_take_does_not_leave_a_hold(self):
        # R5-1: saved while a tracked take was queued but not sent; it was then sent (the host
        # holds it), the guest crashes back to the save and untracks: nothing stays held
        s, host, (g,) = self.coop()
        host.stack_override["bolts"] = 5  # two stacks (v1.4.0 would join them)
        self.deposit(host, host.give("bolts", 5), 0, 0)
        self.deposit(host, host.give("bolts", 5), 2, 0)
        s.settle()
        del host.stack_override["bolts"]
        s.latency = 0.6
        track(g, "bolts", 10)
        for _ in range(40):
            s.run(0.05)
            rs = [r for r in g.journal() if r.get("k") == "take"]
            if len(rs) == 2 and not rs[1].get("x"):
                break
        g.save()  # the second take queued, not sent
        for _ in range(80):
            s.run(0.05)
            if len([e for e in host.ledger_entries() if e["hc"] != ""]) == 1 and \
                    any(r.get("k") == "take" and r.get("x") for r in g.journal()) and \
                    bag_units(g, "bolts") == 5:
                break
        self.assertEqual(bag_units(g, "bolts"), 5)
        g.crash()
        g.tracked.clear()
        s.latency = 0.1
        s.join(g)
        s.settle(60)
        s.run(5.0)
        s.settle(60)
        self.assertTrue(all(e["hc"] == "" for e in host.ledger_entries()), host.ledger_entries())
        # the first 5 were taken after the save the guest went back to: gone with the rollback,
        # never paid twice (see RollbackTests); the second stack is free again
        self.assertEqual(shared_units(host, "bolts"), 5)

    def test_a_batch_no_longer_needed_is_not_sent(self):
        # R5-2a: 8 takes queued, the player untracks after the first is sent: the rest are dropped
        s, host, (g,) = self.coop()
        for c in range(8):
            self.deposit(host, host.give("bolts", 1), c, 0)
        s.settle()
        sent = self.spy_calls(s, g)
        s.latency = 0.5
        track(g, "bolts", 8)
        for _ in range(60):
            s.run(0.05)
            if any(x.get("k") == "take" for x in sent):
                break
        g.tracked.clear()
        s.latency = 0.1
        s.settle(60)
        s.run(3.0)
        s.settle(60)
        self.assertLessEqual(len([x for x in sent if x.get("k") == "take"]), 2)
        self.assertLessEqual(bag_units(g, "bolts"), 2)

    def test_three_items_do_not_book_the_same_bag_cells(self):
        # R5-2b: eight free cells, eight bandage stacks, a bolt stack and an ammo stack, all three
        # tracked: the bandages fill the bag, nothing is refused
        s, host, (g,) = self.coop()
        for c in range(8):
            self.deposit(host, host.give("bandage", 5), c, 0)
        self.deposit(host, host.give("bolts", 50), 0, 2)
        self.deposit(host, host.give("ammo_545", 60), 2, 2)
        s.settle()
        sent = self.spy_calls(s, g)
        g.bag_cells = 8
        g.tracked["bandage"] = [{"kind": "craft", "makes": "x", "need": 40.0}]
        g.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 50.0}]
        g.tracked["ammo_545"] = [{"kind": "craft", "makes": "x", "need": 60.0}]
        s.run(15.0)
        s.settle()
        refused = [x for x in sent if x.get("k") == "done" and x.get("q") == 0]
        self.assertEqual(len(refused), 0)
        self.assertEqual(len(g.bag), 8)

    def test_an_item_needed_again_and_again_does_not_starve_the_others(self):
        # R5-3: ammo and bolts come first and are put back every second: the bandage still comes
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ammo_545", 10), 0, 0)
        self.deposit(host, host.give("bolts", 10), 2, 0)
        self.open_shared(host)
        host.click(*page_btn(1))
        loot = host.give("bandage", 1)
        host.drop_on(loot, *cell(0, 0))
        s.settle()
        self.assertEqual(shared_units(host, "bandage"), 1)
        track(g, "ammo_545", 10)
        track(g, "bolts", 10)
        track(g, "bandage", 1)
        for _ in range(30):
            s.run(1.0)
            for l in list(g.bag):
                if l["item"] in ("ammo_545", "bolts"):
                    self.deposit(g, l, 4 if l["item"] == "bolts" else 6, 4)
                    g.close_inventory()
            if bag_units(g, "bandage") >= 1:
                break
        self.assertEqual(bag_units(g, "bandage"), 1)

    def test_a_new_session_keeps_the_count_guard(self):
        # R5-4: just delivered, then the player starts hosting the same save; counts lag 1.5 s
        s, a = self.solo()
        self.deposit(a, a.give("bolts", 5), 0, 0)
        self.deposit(a, a.give("bolts", 5), 2, 0)
        a.close_inventory()
        s.settle()
        g = self.mk("G", s)
        s.run(1.0)
        a.count_lag = 1.5
        track(a, "bolts", 5)
        for _ in range(60):
            s.run(0.05)
            if bag_units(a, "bolts") >= 5:
                break
        s.start(a, [g])
        s.run(6.0)
        s.settle()
        self.assertEqual(bag_units(a, "bolts"), 5)


class NoShortCircuitSupply(SupplyTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
