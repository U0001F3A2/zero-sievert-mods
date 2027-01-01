"""Regression tests for findings of the adversarial review (Codex + review workflow).

Each test failed against the code before its fix. Run: python -B -m unittest discover -s tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zsmock  # noqa: E402
from test_mod import Base, cell, page_btn, TAB, TAKE_TRACKED, squad_units  # noqa: E402


WEAPON_SLOT_1 = (764, 180, 1084, 312)  # inventory_exec_player_gear.ui


def tooltip_box(item_rect, width, height=300):
    """Where tooltip_item.ui puts the game's tooltip: right of the item, else left."""
    l, t, r, b = item_rect
    x1 = r if r + width <= 1920 else l - width
    y1 = min(t, 1080 - height)
    return (x1, y1, x1 + width, y1 + height)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def record_rects(m):
    log = []
    orig = m.env.builtins["DrawRectangle"]

    def rec(env, x1, y1, x2, y2, col, alpha=1, outline=False):
        log.append((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2), col, alpha, outline))
        return orig(env, x1, y1, x2, y2, col, alpha, outline)

    m.env.builtins["DrawRectangle"] = rec
    return log


def opaque_over(log, box):
    return [r for r in log if (not r[6]) and r[5] >= 0.9 and overlaps(r[:4], box)]


class ReviewTests(Base):
    # -- protocol ------------------------------------------------------------------------
    def test_copied_save_cannot_release_another_players_hold(self):
        # C1: G2 plays on a copy of G1's save (same player id). G1's withdrawal is held, G1's
        # "done" is lost with the session; G2's sync must not release G1's hold.
        s, host, (g1,) = self.coop()
        g2 = self.mk("G2", s)
        g2.files = __import__("copy").deepcopy(g1.files)
        g2.fire("enter_hub")
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g1.view(0)[0]
        self.open_shared(g1)
        s.end_session_after_handler_next = 0
        g1.click(*cell(int(v[4]), int(v[5])))
        steps = 0
        while host.ledger_entries()[0]["hc"] == "" and steps < 60:  # the take reaches the host...
            s.run(1.0 / 60.0)
            steps += 1
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")
        s.drop_request_next = 100  # ...its answer comes back, but g1's "done" never arrives
        s.run(1.0)
        self.assertEqual(len(g1.bag), 1)
        s.end()
        s.drop_request_next = 0
        s.run(1.0)
        s.start(host, [g2])
        s.settle()
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")  # still held for g1
        s.end()
        s.run(1.0)
        s.start(host, [g1])
        s.settle()
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g1, g2], "ak74"), 1)

    def test_copy_refused_for_another_account_does_not_answer_the_owner(self):
        # C1 follow-up (Codex): the copy's "done" is refused for its Steam account; that refusal
        # must not be kept as the answer to the owner's own "done" (same player id, same op id)
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g.view(0)[0]
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        steps = 0
        while host.ledger_entries()[0]["hc"] == "" and steps < 60:
            s.run(1.0 / 60.0)
            steps += 1
        s.drop_request_next = 1  # g's "done" is lost
        s.run(0.5)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])
        s.end()
        s.run(1.0)
        f = self.mk("F", s)
        f.files = __import__("copy").deepcopy(g.files)
        f.fire("enter_hub")
        s.start(host, [f])
        s.run(3.0)
        s.end()
        s.run(1.0)
        for _ in range(2):
            s.start(host, [g])
            s.run(4.0)
            s.end()
            s.run(1.0)
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g, f], "ak74"), 1)

    def test_full_journal_for_one_host_does_not_block_others(self):
        # C2: 64 transfers wait for host H1; with host H2 the player can still use the stash
        s = zsmock.Session()
        h1 = self.mk("H1", s)
        h2 = self.mk("H2", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(h1, [g])
        s.run(2.0)
        s.drop_request_next = 1000
        g.open_stash()
        g.frame()
        for _ in range(64):
            g.fire("item_action", g.give("bandage", 1), "shared_stash_coop.put")
        s.run(1.0)
        self.assertEqual(len(g.journal()), 64)
        s.end()
        s.drop_request_next = 0
        s.run(1.0)
        s.start(h2, [g])
        s.run(3.0)
        self.deposit(g, g.give("bolts", 5))
        s.run(5.0)
        self.assertEqual([e["loot"]["item"] for e in h2.ledger_entries()], ["bolts"])

    def test_host_migration_publishes_the_new_hosts_stash(self):
        # C3: a mod's game mode with host migration: after A hands over to B, B's stash is shown
        # and deposits made after the hand-over go to B
        s, a, (b,) = self.coop()
        self.deposit(a, a.give("ak74"))
        s.settle()
        s.migrate(b)
        s.run(2.0)
        self.assertEqual(b.g("ss_meta")["lid"], b.g("ss_own_lid"))
        self.assertEqual(a.g("ss_meta")["lid"], b.g("ss_own_lid"))
        self.deposit(a, a.give("bolts", 3))
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in b.ledger_entries()], ["bolts"])
        self.assertEqual(a.journal(), [])

    def test_no_entry_is_hidden_when_shared_state_is_full(self):
        # C4: long non-ASCII item ids: every accepted item must stay visible (and takeable);
        # what can't be shown is refused and given back
        long_id = "가" * 64
        zsmock.ITEMS[long_id] = (1, 1, 1, False, False)
        try:
            s, a = self.solo()
            a.open_stash()
            a.frame()
            for _ in range(350):
                a.fire("item_action", a.give(long_id, 1), "shared_stash_coop.put")
            s.run(2.0)
            shown = sum(len(a.view(p)) for p in range(5))
            self.assertEqual(shown, len(a.ledger_entries()))
            self.assertEqual(a.units(long_id), 350)
            self.assertEqual(a.journal(), [])
        finally:
            del zsmock.ITEMS[long_id]

    def test_oversized_call_gives_the_item_back_and_does_not_block(self):
        # C6: an item whose JSON is under the character cap but over the 8 KB call cap
        s, host, (g,) = self.coop()
        big = g.give("ak74", 1, note="\U0001F600" * 2100)
        self.deposit(g, big)
        s.run(3.0)
        self.assertEqual(g.units("ak74"), 1)
        self.assertEqual(len([l for l in g.bag if l["item"] == "ak74"]), 1)
        self.deposit(g, g.give("bolts", 2))
        s.settle(60)
        self.assertEqual([e["loot"]["item"] for e in host.ledger_entries()], ["bolts"])
        self.assertEqual(g.journal(), [])

    def test_stack_limit_change_during_delivery_loses_nothing(self):
        # C7: another mod lowers a stack limit from its item_acquired handler mid-delivery
        s, a = self.solo()
        a.stack_override["bandage"] = 10
        self.deposit(a, a.give("bandage", 10))
        s.run(1.0)
        a.stack_override["bandage"] = 5

        def lower(m, loot):
            m.stack_override["bandage"] = 2

        a.acquired_hooks.append(lower)
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertEqual(a.units("bandage"), 10)

    # -- UI ----------------------------------------------------------------------------------
    def test_fast_drag_moves_and_never_withdraws(self):
        # C8: press and release one drawn frame apart, far apart: a move, not a withdrawal
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 0, 0)
        s.run(1.0)
        a.mouse = [float(cell(0, 0)[0]), float(cell(0, 0)[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.mouse = [float(cell(5, 5)[0]), float(cell(5, 5)[1]), False]
        a.frame()
        s.run(1.0)
        self.assertEqual(a.bag, [])
        e = a.ledger_entries()[0]
        self.assertEqual((e["x"], e["y"]), (5, 5))
        # released outside the panel and off the bag (on a gear slot): it stays
        a.mouse = [float(cell(5, 5)[0]), float(cell(5, 5)[1]), False]
        a.frame()
        a.mouse[2] = True
        a.frame()
        a.mouse = [900.0, 400.0, False]
        a.frame()
        s.run(1.0)
        self.assertEqual(a.bag, [])
        self.assertEqual(len(a.ledger_entries()), 1)

    def test_button_held_across_reopening_does_not_click(self):
        # C9: the inventory reopens while the button is already held: its release is no click
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 0, 0)
        s.run(1.0)
        a.close_inventory()
        a.mouse = [float(cell(0, 0)[0]), float(cell(0, 0)[1]), True]
        a.frame()
        a.open_stash()
        a.env.globals["ss_open_stash"] = True
        a.frame()
        a.mouse[2] = False
        a.frame()
        s.run(1.0)
        self.assertEqual(a.bag, [])

    def test_take_tracked_twice_takes_only_what_is_needed(self):
        # C10: two clicks before the first answer must not take twice the need
        s, host, (g,) = self.coop()
        for _ in range(2):
            self.deposit(host, host.give("bolts", 5))
        s.settle()
        g.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 5.0}]
        self.open_shared(g)
        g.click(*TAKE_TRACKED)
        g.click(*TAKE_TRACKED)
        s.settle()
        self.assertEqual(sum(l["quantity"] for l in g.bag if l["item"] == "bolts"), 5)

    def test_trader_stock_drop_says_why(self):
        # C11 (v1.3): no panel on the trader screen: the trader's stock dropped where the panel
        # was is not taken
        s, a = self.solo()
        a.open_trader()
        a.frame()
        a.click(*TAB)
        stock = {"item": "bandage", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        a.drop_on(stock, *cell(2, 2), origin="other inventory")
        self.assertEqual(a.ledger_entries(), [])
        self.assertEqual(a.over_mod_ui, 0)

    def test_no_control_on_the_games_sort_button(self):
        # W3: the stash's sort button [1680, 160, 1720, 200] (inventory_stash.ui) has no mod
        # button on it (Swap was there; with it gone, C12's per-save layout is gone too)
        # v1.3.1 (Codex): the panel doesn't paint over it either, and a press on it is the game's:
        # the panel makes way for the sort menu
        s, a = self.solo()
        self.open_shared(a)
        hits = [(x, y) for x in range(1680, 1720, 4) for y in range(160, 200, 4)
                if a.env.call(a.env.globals["SsButtonAt"], float(x), float(y)) != ""]
        self.assertEqual(hits, [])
        log = record_rects(a)
        a.frame()
        self.assertEqual(opaque_over(log, (1681, 161, 1719, 199)), [])
        a.click(1700, 180)
        self.assertNotIn("ui", a.files)
        self.assertFalse(a.g("ss_open_stash"))

    # -- review workflow findings (W) -------------------------------------------------------
    def hover(self, m, x, y, loot, where):
        log = record_rects(m)
        m.mouse = [float(x), float(y), False]
        m.fire("inventory_item_hover", loot, where)
        del log[:]
        m.frame()
        return log

    def test_tooltip_of_an_equipped_gun_is_not_covered(self):
        # W1: the game puts a gun's tooltip (600 wide) right of its slot, over the shared page
        s, a = self.solo()
        self.open_shared(a)
        gun = {"item": "ak74", "quantity": 1.0, "durability": 80.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        log = self.hover(a, 924, 246, gun, "weapon slot 1")
        self.assertEqual(opaque_over(log, tooltip_box(WEAPON_SLOT_1, 600)), [])
        a.mouse = [1400.0, 500.0, False]  # back on the panel: it is drawn again
        a.frame()
        a.frame()
        a.frame()
        log = record_rects(a)
        a.frame()
        self.assertTrue(opaque_over(log, (1204, 164, 1724, 932)))

    def test_tooltip_of_a_sell_table_item_is_not_covered(self):
        # W1, trader screen
        s, a = self.solo()
        a.open_trader()
        a.frame()
        a.click(*TAB)
        vest = {"item": "armor_vest", "quantity": 1.0, "durability": 70.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        log = self.hover(a, 1084, 256, vest, "player inventory")
        self.assertEqual(opaque_over(log, tooltip_box((1052, 224, 1116, 288), 600)), [])

    def test_bag_items_far_from_the_panel_keep_it_shown(self):
        # W1: a bag item in the first columns: its tooltip ends before the panel
        s, a = self.solo()
        self.open_shared(a)
        b = {"item": "bandage", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        log = self.hover(a, 164, 256, b, "player inventory")
        self.assertTrue(opaque_over(log, (1204, 164, 1724, 932)))
        # the bag's last column: a 700-wide tooltip would reach the panel
        b["x"] = 7.0
        log = self.hover(a, 612, 256, b, "player inventory")
        self.assertEqual(opaque_over(log, (1204, 164, 1724, 932)), [])

    def test_right_click_on_a_stash_tab_shows_the_stash(self):
        # W1: a right click on a page tab opens the game's icon picker beside it (left, over the
        # shared page): the shared page closes for it
        s, a = self.solo()
        self.open_shared(a)
        a.mouse = [1784.0, 174.0, False]
        a.frame()
        a.rmouse = True
        a.frame()
        a.rmouse = False
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))

    def test_sell_table_drop_says_why_and_shows_no_green(self):
        # W2 (v1.3): no panel on the trader's screen: an item laid out to sell and dropped where
        # the panel was is not taken, and nothing of ours lights up
        s, a = self.solo()
        a.open_trader()
        a.frame()
        a.click(*TAB)
        laid_out = {"item": "armor_vest", "quantity": 1.0, "durability": 70.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        log = record_rects(a)
        a.drop_on(laid_out, *cell(2, 2), origin="sell inventory", src=(1084, 256))
        s.run(1.0)
        self.assertEqual(a.ledger_entries(), [])
        self.assertEqual(a.over_mod_ui, 0)
        self.assertEqual([r for r in log if r[4] == "#5E8C4A"], [])

    def test_quest_item_drag_shows_no_green(self):
        # W2: quest items are refused: the preview says so before the drop
        s, a = self.solo()
        self.open_shared(a)
        log = record_rects(a)
        q = a.give("quest_doc", 1)
        a.drop_on(q, *cell(2, 2))
        s.run(1.0)
        self.assertEqual(a.ledger_entries(), [])
        self.assertEqual([r for r in log if r[4] == "#5E8C4A"], [])

    def test_hosting_from_the_menu_shares_no_earlier_save(self):
        # W4: shared state from solo play carries into a session; a host still in the menu must
        # not show the guests the stash of the save it played before
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = self.mk("G", s)
        s.run(1.0)
        host.to_menu()
        s.run(1.0)
        s.start(host, [g])
        s.run(2.0)
        self.assertFalse(g.g("ss_view_ok"))
        self.deposit(g, g.give("bolts", 6))
        s.run(1.0)
        host.load_save(({}, [], [[], [], []]))
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertTrue(g.g("ss_view_ok"))
        self.assertEqual(g.g("ss_meta")["lid"], host.files["ledger"]["lid"])

    def test_guest_on_a_copy_of_the_hosts_save_sees_the_stash(self):
        # W5: the guest's own stash has the host's id (a copied save): it still sees the host's
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = zsmock.Machine("G", s, strict_and_or=self.STRICT)
        g.files = __import__("copy").deepcopy(host.files)
        g.fire("enter_hub")
        s.run(1.0)
        s.start(host, [g])
        s.run(3.0)
        self.assertTrue(g.g("ss_view_ok"))
        self.open_shared(g)
        g.drop_on(g.give("bandage", 2), *cell(0, 0))
        s.settle(60)
        self.assertEqual([e["loot"]["item"] for e in host.ledger_entries()], ["bandage"])

    def test_host_keeps_full_answers_for_a_bounded_number_of_players(self):
        # W6: every guest save is a new player id. Past the SS_CLIENTS_MAX most recent players, a
        # player keeps only its newest answer (one op at a time: the only one that can be unanswered)
        s, host, (g,) = self.coop()
        cap = int(host.g("SS_CLIENTS_MAX"))
        cids = []
        for i in range(cap + 4):
            if i > 0:
                s.leave(g)
                g.to_menu()
                s.run(0.5)
                g.load_save(({}, [], [[], [], []]))
                s.join(g)
                s.run(1.0)
            for _ in range(2):
                self.deposit(g, g.give("bandage", 1))
                s.settle(60)
            self.assertEqual(g.journal(), [])
            cids.append(g.files["client"]["cid"])
        cl = host.files["ledger"]["cl"]
        full = [c for c, v in cl.items() if len(v["r"]) > 1]
        self.assertEqual(sorted(full), sorted(cids[-cap:]))
        self.assertTrue(all(len(cl[c]["r"]) == 1 for c in cids[:-cap]))

    def test_lost_answer_survives_many_other_players(self):
        # W6 (Codex): the answer to a stored deposit is lost; many other players use the stash;
        # the retried deposit is answered from the receipt, not stored again
        s, host, (g,) = self.coop()
        for _ in range(2):
            self.deposit(g, g.give("bandage", 1))
            s.settle(60)
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("ak74"))
        s.run(1.0)
        self.assertEqual([r["k"] for r in g.journal()], ["put"])
        self.assertEqual(len([e for e in host.ledger_entries() if e["loot"]["item"] == "ak74"]), 1)
        cap = int(host.g("SS_CLIENTS_MAX"))
        for i in range(cap + 2):
            f = self.mk("F%d" % i, s)
            s.start(host, [f])
            s.run(1.0)
            for _ in range(2):
                self.deposit(f, f.give("bandage", 1))
                s.run(1.0)  # (g's own deposit still waits: settle() would wait for it too)
                self.assertEqual(f.journal(), [])
            s.end()
            s.run(0.5)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_copied_host_save_keeps_transfers_for_their_host(self):
        # W5 (Codex): the guest plays a copy of the host's save (same stash id). A deposit the host
        # stored, whose answer was lost with the session, is not stored again in the guest's own stash
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = zsmock.Machine("G", s, strict_and_or=self.STRICT)
        g.files = __import__("copy").deepcopy(host.files)
        g.fire("enter_hub")
        s.run(1.0)
        s.start(host, [g])
        s.run(3.0)
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("ak74"))
        s.run(3.0)
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertEqual(g.ledger_entries(), [])
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_copy_in_solo_keeps_a_steam_players_hold(self):
        # C1/W5 (Codex): the guest plays a copy of the host's save (same player id). Its withdrawal
        # waits for its "done"; the host, solo, syncs with that player id but another account
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = zsmock.Machine("G", s, strict_and_or=self.STRICT)
        g.files = __import__("copy").deepcopy(host.files)
        g.fire("enter_hub")
        s.run(1.0)
        s.start(host, [g])
        s.run(3.0)
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g.view(0)[0]
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        steps = 0
        while host.ledger_entries()[0]["hc"] == "" and steps < 60:
            s.run(1.0 / 60.0)
            steps += 1
        s.drop_request_next = 1
        s.run(0.5)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])
        s.end()
        s.run(3.0)
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_no_transfer_for_the_old_host_after_a_handover(self):
        # C3 (Codex): right after a host change the old host's stash is still shown; nothing is
        # put in until the new host's stash arrives
        s, a, (b, c) = self.coop(2)
        s.migrate(b)
        self.deposit(c, c.give("bolts", 3))
        self.assertEqual(c.journal(), [])
        self.assertEqual(sum(l["quantity"] for l in c.bag if l["item"] == "bolts"), 3)
        s.run(2.0)
        self.deposit(c, [l for l in c.bag if l["item"] == "bolts"][0])
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in b.ledger_entries()], ["bolts"])
        self.assertEqual(c.journal(), [])

    def test_press_does_not_carry_over_to_another_stash(self):
        # C3 (Codex): A's item 1 is a bandage, B's item 1 is a rifle. C presses A's bandage, the
        # host changes to B while the button is down, and C lets go: nothing is taken
        s = zsmock.Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        c = self.mk("C", s)
        s.run(1.0)
        self.deposit(b, b.give("ak74"))
        s.run(1.0)
        s.start(a, [b, c])
        s.run(2.0)
        self.deposit(a, a.give("bandage", 1))
        s.settle()
        self.assertEqual(b.ledger_entries()[0]["u"], a.ledger_entries()[0]["u"])
        self.open_shared(c)
        v = c.view(0)[0]
        x, y = cell(int(v[4]), int(v[5]))
        c.mouse = [float(x), float(y), True]
        c.frame()
        s.migrate(b)
        s.run(2.0)
        c.mouse = [float(x), float(y), False]
        c.frame()
        s.settle()
        self.assertEqual(c.units("ak74"), 0)
        self.assertEqual(c.units("bandage"), 0)
        self.assertEqual(len(b.ledger_entries()), 1)

    def test_full_publish_never_shows_one_stash_under_anothers_meta(self):
        # C4 (Codex): B takes over A's session; B's first page can't be shared until A's big pages
        # are replaced. Nobody may see one of A's pages under B's meta
        big = "가" * 64
        zsmock.ITEMS[big] = (1, 1, 1, False, False)
        try:
            def ledger(lid, pages):
                out, u = [], 1
                for items in pages:
                    es = []
                    for n, it in enumerate(items):
                        es.append({"u": float(u), "x": float(n % 8), "y": float(n // 8), "w": 1.0, "h": 1.0,
                                   "hc": "", "ht": "", "hs": "",
                                   "loot": {"item": it, "quantity": 1.0, "durability": 100.0}})
                        u += 1
                    out.append(es)
                return {"v": 1.0, "lid": lid, "next": float(u), "pages": out, "cl": {}}

            s = zsmock.Session()
            a = zsmock.Machine("A", s, strict_and_or=self.STRICT)
            a.files["ledger"] = ledger("LA", [["bandage"], [big] * 88, [big] * 88, [big] * 88, []])
            b = zsmock.Machine("B", s, strict_and_or=self.STRICT)
            b.files["ledger"] = ledger("LB", [[big] * 40, [], [], [], []])
            c = self.mk("C", s)
            for m in (a, b):
                m.fire("enter_hub")
            s.run(1.0)
            s.start(a, [b, c])
            s.run(3.0)
            self.assertEqual(c.g("ss_meta")["lid"], "LA")
            s.migrate(b)
            want = [sorted((e["u"], e["loot"]["item"]) for e in pg) for pg in b.files["ledger"]["pages"]]
            for _ in range(240):
                s.run(1.0 / 60.0)
                if c.g("ss_view_ok") and c.g("ss_meta")["lid"] == "LB":
                    got = [sorted((v[0], v[1]) for v in c.view(p)) for p in range(5)]
                    self.assertEqual(got, want)
            self.assertTrue(c.g("ss_view_ok"))
            self.assertEqual(c.g("ss_meta")["lid"], "LB")
        finally:
            del zsmock.ITEMS[big]

    def test_guest_sees_the_hosts_name(self):
        # the name is not in the shared state any more: each game reads the host's own
        s, a, (b, c) = self.coop(2)
        c.open_stash()
        c.frame()
        c.click(*TAB)
        self.assertEqual(c.g("ss_msg"), "Shared stash of Host")
        s.migrate(b)
        s.run(2.0)
        c.close_inventory()
        c.frame()
        c.open_stash()
        c.frame()
        c.click(*TAB)
        c.click(*TAB)
        self.assertEqual(c.g("ss_msg"), "Shared stash of G1")

    # -- Codex, round 3 ---------------------------------------------------------------------
    def test_steam_answer_survives_lan_transfers(self):
        # W5/W6: the answer to a Steam deposit is lost; the same player then makes 64 transfers with
        # that host over LAN (another stream of ops): the Steam deposit is still answered, not redone
        s, host, (g,) = self.coop()
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("ak74"))
        s.run(1.0)
        self.assertEqual([r["k"] for r in g.journal()], ["put"])
        s.lan = True
        s.start(host, [g])
        s.run(2.0)
        g.open_stash()
        g.frame()
        for _ in range(64):
            g.fire("item_action", g.give("bandage", 1), "shared_stash_coop.put")
            s.run(0.3)
        s.run(5.0)
        self.assertEqual([r["k"] for r in g.journal()], ["put"])  # the Steam one still waits
        s.end()
        s.run(1.0)
        s.lan = False
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_copy_on_another_account_does_not_push_out_an_answer(self):
        # W6: a copy of G's save (same player id) on another account makes a transfer, then many
        # other players use the stash: G's lost answer is still there for G's retry
        s, host, (g,) = self.coop()
        f = zsmock.Machine("F", s, strict_and_or=self.STRICT)
        f.files = __import__("copy").deepcopy(g.files)
        f.fire("enter_hub")
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("ak74"))
        s.run(1.0)
        s.start(host, [f])
        s.run(2.0)
        self.deposit(f, f.give("bandage", 1))
        s.run(1.0)
        s.end()
        s.run(0.5)
        cap = int(host.g("SS_CLIENTS_MAX"))
        for i in range(cap + 1):
            o = self.mk("O%d" % i, s)
            s.start(host, [o])
            s.run(1.0)
            for _ in range(2):
                self.deposit(o, o.give("bandage", 1))
                s.run(1.0)
            s.end()
            s.run(0.5)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_withdrawal_never_makes_a_page_bigger(self):
        # C4: a page is shared as big as it was accepted; being taken must not add a byte (a full
        # stash could then not be shared, and the "done" that frees the item never sent)
        import json as _json
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 1))
        s.run(1.0)
        before = len(_json.dumps(a.local_state["shared_stash_coop:p0"], ensure_ascii=False, separators=(",", ":")))
        led = a.files["ledger"]
        a.env.call(a.env.globals["SsOpTake"], "c", "o", {"u": led["pages"][0][0]["u"]}, "")
        a.env.call(a.env.globals["SsPublish"], False)
        after = len(_json.dumps(a.local_state["shared_stash_coop:p0"], ensure_ascii=False, separators=(",", ":")))
        self.assertEqual(a.local_state["shared_stash_coop:p0"][0][8], "h")
        self.assertEqual(after, before)

    def test_handover_before_the_guest_read_the_shared_stash(self):
        # C3: C got A's shared stash but had not looked at it yet (no timer tick) when B took over
        s = zsmock.Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        c = self.mk("C", s)
        s.run(1.0)
        s.start(a, [b, c])
        s.run(0.25)
        s.migrate(b)
        self.deposit(c, c.give("bolts", 3))
        self.assertEqual(c.journal(), [])
        s.settle()
        self.assertEqual(a.ledger_entries(), [])

    def test_handover_then_session_end_leaves_every_stash_usable(self):
        # C3: A hands over to B, the session ends: A (solo) uses its own stash again
        s, a, (b, c) = self.coop(2)
        s.migrate(b)
        s.run(0.25)
        s.end()
        s.run(2.0)
        self.deposit(a, a.give("bolts", 3))
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in a.ledger_entries()], ["bolts"])

    def test_quick_handover_back_leaves_every_stash_usable(self):
        # C3: A -> B -> A before B's stash reached anyone
        s, a, (b, c) = self.coop(2)
        s.migrate(b)
        s.run(0.05)
        s.migrate(a)
        s.run(3.0)
        for m in (a, b, c):
            m.open_stash()
            m.frame()
            self.assertTrue(m.g("ss_view_ok"), m.name)
            self.assertEqual(m.g("ss_meta")["lid"], a.files["ledger"]["lid"], m.name)
            m.close_inventory()
        self.deposit(c, c.give("bolts", 3))
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in a.ledger_entries()], ["bolts"])

    def test_take_tracked_press_does_not_carry_over(self):
        # C3: "Take tracked" pressed on A's stash, released after B's arrived: nothing is taken
        s = zsmock.Session()
        a = self.mk("A", s)
        b = self.mk("B", s)
        c = self.mk("C", s)
        s.run(1.0)
        self.deposit(b, b.give("bolts", 5))
        s.run(1.0)
        s.start(a, [b, c])
        s.run(2.0)
        c.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 5.0}]
        self.open_shared(c)
        c.mouse = [float(TAKE_TRACKED[0]), float(TAKE_TRACKED[1]), True]
        c.frame()
        s.migrate(b)
        s.run(2.0)
        n0 = len(c.logs)
        c.mouse[2] = False
        c.frame()
        s.settle()
        # the press did nothing (v1.1: what C tracks still comes by itself, once)
        said = [l for l in c.logs[n0:] if "for tracked crafts and quests" in str(l) or "Nothing here is needed" in str(l)]
        self.assertEqual(said, [])
        self.assertLessEqual(c.units("bolts"), 5)

    def test_drop_held_across_a_handover_is_not_put_in(self):
        # C3: an item from the bag held over A's shared page, let go after B's arrived
        s, a, (b, c) = self.coop(2)
        self.open_shared(c)
        loot = c.give("bolts", 3)
        x, y = cell(2, 2)
        c.mouse = [400.0, 600.0, True]
        c.frame()
        c.drag = {"loot": loot, "from": "player inventory"}
        c.frame()
        c.mouse = [float(x), float(y), True]
        c.frame()
        s.migrate(b)
        s.run(2.0)
        c.mouse[2] = False
        c.frame()
        c.drag = None
        c.fire("item_dropped_on_mod_ui", loot, "player inventory", float(x), float(y))
        c.frame()
        s.settle()
        self.assertEqual(b.ledger_entries(), [])
        self.assertEqual(c.units("bolts"), 3)
        self.assertIn("changed", c.g("ss_msg"))

    def test_transfers_waiting_for_one_host_do_not_fill_a_copys_room(self):
        # W5: 64 transfers wait for H1; with H2 (a copy of H1's save: same id, other account) the
        # player can still use H2's stash
        s = zsmock.Session()
        h1 = self.mk("H1", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(h1, [g])
        s.run(2.0)
        s.drop_request_next = 1000
        g.open_stash()
        g.frame()
        for _ in range(64):
            g.fire("item_action", g.give("bandage", 1), "shared_stash_coop.put")
        s.run(1.0)
        self.assertEqual(len(g.journal()), 64)
        s.end()
        s.drop_request_next = 0
        s.run(1.0)
        h2 = zsmock.Machine("H2", s, strict_and_or=self.STRICT)
        h2.files = __import__("copy").deepcopy(h1.files)
        h2.fire("enter_hub")
        s.run(1.0)
        s.start(h2, [g])
        s.run(3.0)
        self.deposit(g, g.give("bolts", 3))
        s.run(3.0)
        self.assertIn("bolts", [e["loot"]["item"] for e in h2.ledger_entries()])

    def test_late_joiner_sees_the_new_hosts_name(self):
        # after a host change to slot 1, a player who joins later names the real host
        s, a, (b,) = self.coop()
        s.migrate(b)
        s.run(2.0)
        d = self.mk("D", s)
        s.join(d)
        s.run(2.0)
        d.open_stash()
        d.frame()
        d.click(*TAB)
        self.assertEqual(d.g("ss_msg"), "Shared stash of G1")

    # -- Codex, round 4 ---------------------------------------------------------------------
    def test_copy_run_by_another_host_account_keeps_the_answer(self):
        # W5/W6: H1's answer to G's deposit is lost. H2 runs a copy of H1's save (another account)
        # and G makes 64 transfers there; then H1 runs H2's save. G's deposit is answered, not redone
        import copy
        s = zsmock.Session()
        h1 = self.mk("H1", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(h1, [g])
        s.run(2.0)
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("ak74"))
        s.run(1.0)
        self.assertEqual([r["k"] for r in g.journal()], ["put"])
        self.assertEqual(len(h1.ledger_entries()), 1)
        h2 = zsmock.Machine("H2", s, strict_and_or=self.STRICT)
        h2.files = copy.deepcopy(h1.files)
        h2.fire("enter_hub")
        s.run(1.0)
        s.start(h2, [g])
        s.run(3.0)
        g.open_stash()
        g.frame()
        for _ in range(64):
            g.fire("item_action", g.give("bandage", 1), "shared_stash_coop.put")
            s.run(0.3)
        s.run(3.0)
        self.assertEqual([r["k"] for r in g.journal()], ["put"])  # the rifle still waits for H1
        g.close_inventory()
        s.end()
        s.run(1.0)
        h1.files = copy.deepcopy(h2.files)
        h1.fire("enter_hub")
        s.run(1.0)
        s.start(h1, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([h1, g], "ak74"), 1)

    def test_settlement_waits_for_the_account_that_holds_the_item(self):
        # W5: a withdrawal asked for over LAN is granted over Steam (held for G's account); its
        # settlement is lost. Over LAN it is not refused and dropped: it waits for Steam
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = self.mk("G", s)
        s.run(1.0)
        self.deposit(host, host.give("ak74"))
        s.run(1.0)
        s.lan = True
        s.start(host, [g])
        s.run(2.0)
        v = g.view(0)[0]
        self.open_shared(g)
        s.drop_request_next = 1
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.1)
        s.end()
        s.run(1.0)
        self.assertEqual([r["k"] for r in g.journal()], ["take"])
        g.close_inventory()
        s.lan = False
        s.start(host, [g])
        steps = 0
        while host.ledger_entries()[0]["hc"] == "" and steps < 600:
            s.run(1.0 / 60.0)
            steps += 1
        s.drop_request_next = 1
        s.run(0.5)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])
        self.assertEqual(g.units("ak74"), 1)
        s.end()
        s.run(1.0)
        s.drop_request_next = 0
        s.lan = True
        s.start(host, [g])
        s.run(5.0)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])  # kept for G's Steam account
        s.end()
        s.run(1.0)
        s.lan = False
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_hidden_item_pressed_across_a_handover_is_not_put_in(self):
        # C3: C presses the shared panel over a personal-stash item; the host changes before the
        # game's drag of that item shows; C lets go over the new host's panel
        # v1.3: the item lands under C's panel, which closes before the press
        s, a, (b, c) = self.coop(2)
        hidden = {"item": "bolts", "quantity": 5.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        self.open_shared(c)
        c.stash[0].append(hidden)
        c.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), False]
        c.frame()
        self.assertFalse(c.g("ss_open_stash"))
        c.mouse[2] = True
        c.frame()
        s.migrate(b)
        s.run(2.0)
        c.drag = {"loot": hidden, "from": "other inventory"}
        c.frame()
        x, y = cell(2, 2)
        c.mouse = [float(x), float(y), True]
        c.frame()
        c.mouse[2] = False
        c.frame()
        c.drag = None
        c.fire("item_dropped_on_mod_ui", hidden, "other inventory", float(x), float(y))
        c.frame()
        s.settle()
        self.assertIn(hidden, c.stash[0])
        self.assertEqual(b.ledger_entries(), [])

    def test_new_hosts_stash_arriving_before_the_change_is_used(self):
        # C3: B's stash reaches C before C hears of the host change
        s, a, (b, c) = self.coop(2)
        s.migrate(b, late=[c], delay=1.0)
        s.run(4.0)
        c.open_stash()
        c.frame()
        self.assertTrue(c.g("ss_view_ok"))
        self.assertEqual(c.g("ss_meta")["lid"], b.files["ledger"]["lid"])
        c.close_inventory()
        self.deposit(c, c.give("bolts", 3))
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in b.ledger_entries()], ["bolts"])

    # -- Codex, round 5 ---------------------------------------------------------------------
    def test_lan_grant_replayed_over_steam_stays_held_over_lan(self):
        # W5: a withdrawal granted over LAN (answer lost) is delivered over Steam; its settlement
        # is lost. Over LAN again the item stays held (the settlement waits for Steam), not let go
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = self.mk("G", s)
        s.run(1.0)
        self.deposit(host, host.give("ak74"))
        s.run(1.0)
        s.lan = True
        s.start(host, [g])
        s.run(2.0)
        v = g.view(0)[0]
        self.open_shared(g)
        s.end_session_after_handler_next = 1
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")
        self.assertEqual([r["k"] for r in g.journal()], ["take"])
        g.close_inventory()
        s.lan = False
        s.drop_kind = "done"
        s.start(host, [g])
        steps = 0
        while g.units("ak74") == 0 and steps < 600:
            s.run(1.0 / 60.0)
            steps += 1
        s.run(0.5)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])
        s.end()
        s.run(1.0)
        s.lan = True
        s.start(host, [g])
        s.run(5.0)
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")
        s.end()
        s.run(1.0)
        s.lan = False
        s.start(host, [g])
        s.settle(60)
        self.assertEqual(g.journal(), [])
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_settlement_for_one_host_account_keeps_the_item_held_at_a_copy(self):
        # W5: G's settlement waits for Host's account; H2 runs Host's latest save: the item G
        # already has stays held there (it is not let go to be taken again)
        import copy
        s = zsmock.Session()
        host = self.mk("Host", s)
        g = self.mk("G", s)
        s.run(1.0)
        self.deposit(host, host.give("ak74"))
        s.run(1.0)
        s.lan = True
        s.start(host, [g])
        s.run(2.0)
        v = g.view(0)[0]
        self.open_shared(g)
        s.drop_request_next = 1
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.1)
        s.end()
        s.run(1.0)
        g.close_inventory()
        s.lan = False
        s.start(host, [g])
        steps = 0
        while host.ledger_entries()[0]["hc"] == "" and steps < 600:
            s.run(1.0 / 60.0)
            steps += 1
        s.drop_request_next = 1
        s.run(0.5)
        self.assertEqual([r["k"] for r in g.journal()], ["done"])
        s.end()
        s.run(1.0)
        s.drop_request_next = 0
        h2 = zsmock.Machine("H2", s, strict_and_or=self.STRICT)
        h2.files = copy.deepcopy(host.files)
        h2.fire("enter_hub")
        s.run(1.0)
        s.start(h2, [g])
        s.run(5.0)
        self.assertNotEqual(h2.ledger_entries()[0]["hc"], "")
        self.assertEqual([r["k"] for r in g.journal()], ["done"])

    def test_drop_after_promotion_with_no_drag_frame_is_not_put_in(self):
        # C3: C presses a bag item while A hosts and becomes host before any frame shows the drag
        s, a, (b, c) = self.coop(2)
        self.open_shared(c)
        loot = c.give("bolts", 3)
        c.mouse = [400.0, 600.0, False]
        c.frame()
        c.mouse[2] = True
        c.frame()
        s.migrate(c)
        x, y = cell(2, 2)
        c.mouse = [float(x), float(y), False]
        c.fire("item_dropped_on_mod_ui", loot, "player inventory", float(x), float(y))
        c.frame()
        s.settle()
        self.assertEqual(c.ledger_entries(), [])
        self.assertEqual(sum(l["quantity"] for l in c.bag if l["item"] == "bolts"), 3)

    def test_hidden_item_drop_with_no_drag_frame_is_not_put_in(self):
        # the game's drop arrives before any frame showed the drag of an item under the panel
        # (v1.3: the item landing under the panel closes it first)
        s, a = self.solo()
        hidden = {"item": "bolts", "quantity": 5.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        self.open_shared(a)
        a.stash[0].append(hidden)
        a.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), False]
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.mouse[2] = True
        a.frame()
        x, y = cell(2, 2)
        a.mouse = [float(x), float(y), False]
        a.fire("item_dropped_on_mod_ui", hidden, "other inventory", float(x), float(y))
        a.frame()
        s.run(1.0)
        self.assertIn(hidden, a.stash[0])
        self.assertEqual(self.entries(a), [])

    def test_press_from_before_the_screen_closed_does_not_count(self):
        # the inventory reopens with the button already held over an item under the panel; the
        # game's drop of that item is not put in (the last press seen was on an earlier screen)
        # (v1.3: the item got on the page while the screen was shut: the panel closes on reopen)
        s, a = self.solo()
        hidden = {"item": "bolts", "quantity": 5.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        self.open_shared(a)
        a.mouse = [400.0, 600.0, False]
        a.frame()
        a.click(400, 600)  # a press on this screen, off the panel
        a.close_inventory()
        a.frame()
        a.stash[0].append(hidden)
        x, y = cell(1, 1)
        a.mouse = [float(x), float(y), True]
        a.open_stash()
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.drag = {"loot": hidden, "from": "other inventory"}
        a.frame()
        x2, y2 = cell(2, 2)
        a.mouse = [float(x2), float(y2), True]
        a.frame()
        a.mouse[2] = False
        a.frame()
        a.drag = None
        a.fire("item_dropped_on_mod_ui", hidden, "other inventory", float(x2), float(y2))
        a.frame()
        s.run(1.0)
        self.assertIn(hidden, a.stash[0])
        self.assertEqual(self.entries(a), [])

    def test_put_with_too_much_data_is_refused_by_the_host(self):
        # C6 (Codex): a deposit the host could not give back (loot JSON over SS_LOOT_MAX) is
        # refused at the host too, not only by the deposit screen
        s, host, (g,) = self.coop()
        h = host.handlers["shared_stash_coop:op"]
        loot = {"item": "bandage", "quantity": 1.0, "durability": 100.0, "note": "x" * 2600}
        r = host.env.call(h, float(g.co_slot), {"lid": host.files["ledger"]["lid"], "cid": "c1", "o": "o1",
                                                "k": "put", "page": 0.0, "x": -1.0, "y": -1.0, "loot": loot})
        self.assertEqual((r["ok"], r["why"]), (False, "big"))
        self.assertEqual(host.ledger_entries(), [])

    def test_release_off_the_item_does_not_withdraw(self):
        # C8 (Codex): pressed on the left edge of a shared item, released 7 px to the left, off
        # the panel: no withdrawal
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 1))
        s.run(1.0)
        self.open_shared(a)
        a.mouse = [1209.0, 256.0, True]
        a.frame()
        a.mouse = [1202.0, 256.0, True]
        a.frame()
        a.mouse = [1202.0, 256.0, False]
        a.frame()
        s.run(1.0)
        self.assertEqual(len(a.ledger_entries()), 1)
        self.assertEqual(a.units("bandage"), 1)
        self.assertEqual([l for l in a.bag if l["item"] == "bandage"], [])

    def test_preview_matches_what_can_go_in(self):
        # C11/W2 (Codex): an item with too much data shows no green; an equipped gun on the
        # inventory screen (not the stash's) shows green
        s, a = self.solo()
        self.open_shared(a)
        log = record_rects(a)
        heavy = a.give("bandage", 1, note="x" * 2600)
        a.drop_on(heavy, *cell(2, 2))
        s.run(1.0)
        self.assertEqual([r for r in log if r[4] == "#5E8C4A"], [])
        self.assertIn("too much data", a.g("ss_msg"))
        # v1.3: the panel shows only beside the stash: the equipped gun is dragged there
        log = record_rects(a)
        gun = {"item": "ak74", "quantity": 1.0, "durability": 80.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        x, y = cell(2, 2)
        a.drag = {"loot": gun, "from": "weapon slot 1"}
        a.mouse = [924.0, 246.0, True]  # picked up from its slot...
        a.frame()
        a.mouse = [float(x), float(y), True]  # ...and held over the shared page
        a.frame()
        self.assertTrue([r for r in log if r[4] == "#5E8C4A"])
        a.drag = None
        a.mouse = [float(x), float(y), False]
        a.frame()

    def test_bad_call_keeps_nothing_for_its_sender(self):
        # W6: a call that names no op is answered without a record for its player id
        s, host, (g,) = self.coop()
        lid = host.files["ledger"]["lid"]
        h = host.handlers["shared_stash_coop:op"]
        for k in ("nonsense", "sync"):
            host.env.call(h, float(g.co_slot), {"lid": lid, "cid": "stranger", "o": "x1", "k": k})
        self.deposit(host, host.give("bandage", 1))  # the ledger is saved again
        s.run(1.0)
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertNotIn("stranger", host.files["ledger"]["cl"])

    def test_take_tracked_stays_within_the_hosts_call_rate(self):
        # W8: the host answers at most 30 calls a second from each guest; 20 withdrawals at once
        # on a LAN round trip must all be answered
        s, host, (g,) = self.coop()
        s.latency = 0.004
        host.open_stash()
        host.frame()
        for _ in range(20):
            host.fire("item_action", host.give("bolts", 50), "shared_stash_coop.put")
        host.close_inventory()
        s.run(1.0, step=1.0 / 120.0)
        self.assertEqual(len(host.ledger_entries()), 20)
        g.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 1000.0}]
        self.open_shared(g)
        s.rl_dropped = 0
        g.click(*TAKE_TRACKED)
        s.run(15.0, step=1.0 / 120.0)
        self.assertEqual(s.rl_dropped, 0)
        self.assertEqual(sum(l["quantity"] for l in g.bag if l["item"] == "bolts"), 1000)
        self.assertEqual(g.journal(), [])

    def test_item_names_use_the_games_language_font(self):
        # C13: names (any language) are drawn with the game's font, not the bundled Latin font
        s, a = self.solo()
        self.deposit(a, a.give("ak74"))
        s.run(1.0)
        a.texts.clear()
        v = a.view(0)[0]
        a.mouse = [float(cell(int(v[4]), int(v[5]))[0]), float(cell(int(v[4]), int(v[5]))[1]), False]
        a.frame()
        names = [f for (t, f) in a.texts if t == "Name of ak74"]
        self.assertTrue(names)
        self.assertTrue(all(f is None for f in names))


class NoShortCircuitReview(ReviewTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
