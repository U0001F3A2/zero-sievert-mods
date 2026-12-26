"""Scenario tests: the real mod/init.script on simulated machines (tools/zsmock.py).

Run:  python -B -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from zsmock import Machine, Session  # noqa: E402

# stash-screen geometry (layout 0: the shared page sits where the stash grid is)
TAB = (1784, 958)
TAKE_TRACKED = (1500, 192)


def cell(c, r, gx=1208, gy=224, size=64):
    return (gx + size * c + size // 2, gy + size * r + size // 2)


def page_btn(i):
    return (1232 + 44 * i, 192)


def squad_units(machines, item):
    return sum(m.units(item) for m in machines)


class Base(unittest.TestCase):
    STRICT = False
    def mk(self, name, s, **kw):
        m = Machine(name, s, strict_and_or=self.STRICT, **kw)
        m.fire("enter_hub")
        return m

    def solo(self, **kw):
        s = Session()
        a = self.mk("A", s, **kw)
        s.run(1.0)
        return s, a

    def coop(self, n_guests=1, **kw):
        s = Session()
        host = self.mk("Host", s, **kw)
        guests = [self.mk("G%d" % (i + 1), s, **kw) for i in range(n_guests)]
        s.run(1.0)
        s.start(host, guests)
        s.run(2.0)
        return s, host, guests

    def open_shared(self, m):
        m.open_stash()
        m.frame()
        if not m.g("ss_open_stash"):
            m.click(*TAB)
        self.assertTrue(m.g("ss_open_stash"), "the Shared tab did not open the panel")

    def deposit(self, m, loot, c=0, r=0):
        self.open_shared(m)
        m.drop_on(loot, *cell(c, r))

    def entries(self, m):
        return m.ledger_entries()

    def fill(self, m, item="bandage"):
        """Fill the whole shared stash through the right-click action (SsDeposit). The item's
        stack limit is 1 on every machine from then on, so deposits make 440 entries (v1.4.0
        stacks deposits) and a later one of the item can't join them."""
        for x in m.session.machines:
            x.stack_override[item] = 1
        m.open_stash()
        m.frame()
        n = 0
        for _ in range(5 * 88):
            loot = m.give(item, 1)
            m.fire("item_action", loot, "shared_stash_coop.put")
            n += 1
        return n


class SoloTests(Base):
    def test_load_creates_ledger_and_publishes(self):
        s, a = self.solo()
        self.assertIn("ledger", a.files)
        self.assertTrue(a.g("ss_view_ok"))
        self.assertIn("shared_stash_coop:meta", a.local_state)
        self.assertIn(("shared_stash_coop.put", "*"), a.actions)

    def test_tab_toggles_and_claims_mouse(self):
        s, a = self.solo()
        a.open_stash()
        a.mouse = [TAB[0], TAB[1], False]
        a.frame()
        self.assertEqual(a.over_mod_ui, 2)
        a.click(*TAB)
        self.assertTrue(a.g("ss_open_stash"))
        a.click(*TAB)
        self.assertFalse(a.g("ss_open_stash"))

    def test_deposit_by_drop_then_withdraw_by_click(self):
        s, a = self.solo()
        loot = a.give("ak74", 1, durability=73)
        self.deposit(a, loot, 2, 3)
        s.run(1.0)
        self.assertEqual(a.bag, [])
        es = self.entries(a)
        self.assertEqual(len(es), 1)
        self.assertEqual(es[0]["loot"]["durability"], 73)
        self.assertEqual(a.journal(), [])
        v = a.view(0)
        self.assertEqual(len(v), 1)
        u = v[0][0]
        x, y = v[0][4], v[0][5]
        a.click(*cell(int(x) + 1, int(y)))
        s.run(1.0)
        self.assertEqual(self.entries(a), [])
        self.assertEqual(len(a.bag), 1)
        self.assertEqual(a.bag[0]["item"], "ak74")
        self.assertEqual(a.bag[0]["durability"], 73)
        self.assertEqual(a.journal(), [])
        self.assertTrue(u > 0)

    def test_drop_position_is_respected(self):
        s, a = self.solo()
        loot = a.give("bandage", 3)
        self.deposit(a, loot, 5, 7)
        s.run(1.0)
        e = self.entries(a)[0]
        self.assertEqual((e["x"], e["y"]), (5, 7))

    def test_right_click_action_from_personal_stash(self):
        s, a = self.solo()
        loot = {"item": "bolts", "quantity": 40.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        a.stash[0].append(loot)
        a.open_stash()
        a.frame()
        a.fire("item_action", loot, "shared_stash_coop.put")
        s.run(1.0)
        self.assertEqual(a.stash[0], [])
        self.assertEqual(self.entries(a)[0]["loot"]["quantity"], 40)

    def test_quest_item_refused_before_take(self):
        s, a = self.solo()
        loot = a.give("quest_doc")
        self.deposit(a, loot)
        s.run(1.0)
        self.assertEqual(len(a.bag), 1)
        self.assertEqual(self.entries(a), [])
        self.assertTrue(any("Quest" in t for t in a.logs))

    def test_item_with_too_much_data_refused(self):
        s, a = self.solo()
        loot = a.give("bandage", 1, blob="x" * 3000)
        self.deposit(a, loot)
        s.run(1.0)
        self.assertEqual(len(a.bag), 1)
        self.assertEqual(self.entries(a), [])

    def test_unknown_fields_round_trip(self):
        s, a = self.solo()
        loot = a.give("ak74", 1, durability=55, mods={"scope": "red_dot", "mag": "mag30"}, ammo_id="ammo_545", loaded=27.0)
        self.deposit(a, loot)
        s.run(1.0)
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        got = a.bag[0]
        self.assertEqual(got["mods"], {"scope": "red_dot", "mag": "mag30"})
        self.assertEqual(got["ammo_id"], "ammo_545")
        self.assertEqual(got["loaded"], 27.0)

    def test_withdraw_splits_by_current_stack_limit(self):
        s, a = self.solo()
        a.stack_override["ammo_545"] = 120
        loot = a.give("ammo_545", 120)
        self.deposit(a, loot)
        s.run(1.0)
        del a.stack_override["ammo_545"]  # back to 60
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertEqual(sorted(l["quantity"] for l in a.bag), [60, 60])
        self.assertEqual(self.entries(a), [])

    def test_withdraw_with_full_bag_keeps_item_in_stash(self):
        s, a = self.solo(bag_cells=8)
        loot = a.give("ak74")
        self.deposit(a, loot)
        s.run(1.0)
        a.give("ak74")  # bag full now
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertEqual(len(self.entries(a)), 1)
        self.assertEqual(self.entries(a)[0]["hc"], "")
        self.assertEqual(a.journal(), [])
        self.assertEqual(a.units("ak74"), 2)

    def test_partial_withdraw_when_bag_has_room_for_one_stack(self):
        s, a = self.solo(bag_cells=1)
        a.stack_override["bolts"] = 100
        loot = a.give("bolts", 100)
        self.deposit(a, loot)
        s.run(1.0)
        del a.stack_override["bolts"]  # 50 a stack, room for one stack
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertEqual([l["quantity"] for l in a.bag], [50])
        self.assertEqual(self.entries(a)[0]["loot"]["quantity"], 50)
        self.assertEqual(a.units("bolts"), 100)

    def test_full_stash_refuses_before_take(self):
        s, a = self.solo()
        n = self.fill(a)
        s.run(1.0)
        self.assertEqual(len(self.entries(a)), 5 * 88)
        self.open_shared(a)
        extra = a.give("bandage", 1)
        a.drop_on(extra, *cell(0, 0))
        s.run(1.0)
        self.assertIn(extra, a.bag)
        self.assertEqual(a.units("bandage"), n + 1)
        self.assertEqual(a.journal(), [])

    def test_move_by_drag_and_to_other_page(self):
        s, a = self.solo()
        loot = a.give("bandage", 2)
        self.deposit(a, loot, 0, 0)
        s.run(1.0)
        a.drag_mod(*cell(0, 0), *cell(6, 9))
        s.run(1.0)
        e = self.entries(a)[0]
        self.assertEqual((e["x"], e["y"]), (6, 9))
        a.drag_mod(*cell(6, 9), *page_btn(3))
        s.run(1.0)
        self.assertEqual(len(a.view(3)), 1)
        self.assertEqual(len(a.view(0)), 0)

    def test_page_switch_and_deposit_on_page_button(self):
        s, a = self.solo()
        self.open_shared(a)
        a.click(*page_btn(2))
        self.assertEqual(a.g("ss_page"), 2)
        loot = a.give("bandage", 1)
        a.drop_on(loot, *page_btn(4))
        s.run(1.0)
        self.assertEqual(len(a.view(4)), 1)

    def test_take_tracked(self):
        s, a = self.solo()
        a.stack_override["bolts"] = 30  # two stacks of 30 (v1.4.0 would join them)
        for q in (30, 30):
            l = a.give("bolts", q)
            self.deposit(a, l)
        l = a.give("bandage", 5)
        self.deposit(a, l)
        s.run(1.0)
        del a.stack_override["bolts"]
        a.tracked["bolts"] = [{"kind": "craft", "makes": "x", "need": 40.0}]
        a.click(*TAKE_TRACKED)
        s.run(2.0)
        # only the shortfall: one whole stack and 10 of the other, whose rest stays shared
        self.assertEqual(sum(l["quantity"] for l in a.bag if l["item"] == "bolts"), 40)
        self.assertEqual(sorted((e["loot"]["item"], e["loot"]["quantity"]) for e in self.entries(a)), [("bandage", 5), ("bolts", 20)])

    def test_vanilla_tab_click_closes_panel(self):
        s, a = self.solo()
        self.open_shared(a)
        a.click(1784, 300)
        self.assertFalse(a.g("ss_open_stash"))

    def test_click_through_drag_is_not_deposited(self):
        # v1.3: an item that lands on the stash page under the panel closes it before any press,
        # so the game's drag of that item is never taken for a deposit
        s, a = self.solo()
        hidden = {"item": "bolts", "quantity": 5.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0}
        self.open_shared(a)
        a.stash[0].append(hidden)
        a.mouse = [cell(1, 1)[0], cell(1, 1)[1], False]
        a.frame()
        self.assertFalse(a.g("ss_open_stash"))
        a.mouse[2] = True
        a.frame()
        a.drag = {"loot": hidden, "from": "other inventory"}
        a.frame()
        a.mouse = [cell(2, 2)[0], cell(2, 2)[1], False]
        a.frame()
        a.drag = None
        a.fire("item_dropped_on_mod_ui", hidden, "other inventory", float(cell(2, 2)[0]), float(cell(2, 2)[1]))
        a.frame()
        s.run(1.0)
        self.assertIn(hidden, a.stash[0])
        self.assertEqual(self.entries(a), [])

    def test_drop_elsewhere_ignored(self):
        s, a = self.solo()
        loot = a.give("bandage", 1)
        self.open_shared(a)
        a.fire("item_dropped_on_mod_ui", loot, "player inventory", 300.0, 300.0)
        s.run(1.0)
        self.assertIn(loot, a.bag)

    def test_panel_sits_on_the_stash_grid(self):
        # the shared page replaces the stash grid's view, cell for cell (like a 15th stash page)
        s, a = self.solo()
        self.open_shared(a)
        self.assertEqual((a.g("ss_gx"), a.g("ss_gy"), a.g("ss_c")), (1208, 224, 64))
        a.drop_on(a.give("bandage", 1), *cell(1, 1))
        s.run(1.0)
        e = self.entries(a)[0]
        self.assertEqual((e["x"], e["y"]), (1, 1))

    def test_trader_screen_panel(self):
        # v1.3: no tab and no panel on a trader's screen (the panel would lie over the stock)
        s, a = self.solo()
        a.open_trader()
        a.frame()
        a.click(*TAB)
        self.assertFalse(a.g("ss_open_other"))
        loot = a.give("bandage", 2)
        a.drop_on(loot, *cell(3, 3))
        s.run(1.0)
        self.assertEqual(self.entries(a), [])
        self.assertIn(loot, a.bag)

    def test_not_in_hub(self):
        s, a = self.solo()
        a.in_hub = False
        loot = a.give("bandage", 1)
        a.open_stash()
        a.fire("item_action", loot, "shared_stash_coop.put")
        s.run(1.0)
        self.assertIn(loot, a.bag)


class CoopTests(Base):
    def test_guest_sees_host_stash_and_deposits_into_it(self):
        s, host, (g,) = self.coop()
        self.assertTrue(g.g("ss_view_ok"))
        loot = g.give("ammo_545", 45)
        self.deposit(g, loot, 1, 1)
        s.settle()
        self.assertEqual(g.bag, [])
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertEqual(g.ledger_entries(), [])
        self.assertEqual(len(g.view(0)), 1)
        self.assertEqual(len(host.view(0)), 1)

    def test_guest_withdraws_what_host_put(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74", 1, durability=81))
        s.settle()
        v = g.view(0)[0]
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.settle()
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(g.bag[0]["item"], "ak74")
        self.assertEqual(g.bag[0]["durability"], 81)

    def test_both_take_same_item(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = host.view(0)[0]
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))  # guest's call is in flight...
        host.click(*cell(int(v[4]), int(v[5])))  # ...host takes it at once
        s.settle()
        self.assertEqual(squad_units([host, g], "ak74"), 1)
        self.assertEqual(len(host.bag) + len(g.bag), 1)

    def test_dropped_request_is_retried_once(self):
        s, host, (g,) = self.coop()
        s.drop_request_next = 1
        self.deposit(g, g.give("bolts", 20))
        s.settle()
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertEqual(squad_units([host, g], "bolts"), 20)

    def test_dropped_reply_put_not_applied_twice(self):
        s, host, (g,) = self.coop()
        s.drop_reply_next = 1
        self.deposit(g, g.give("bolts", 20))
        s.settle()
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertEqual(squad_units([host, g], "bolts"), 20)

    def test_dropped_reply_take_not_paid_twice(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g.view(0)[0]
        s.drop_reply_next = 1
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.settle()
        self.assertEqual(len(g.bag), 1)
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_random_network_faults_conserve(self):
        s, host, (g1, g2) = self.coop(2)
        s.drop_request_prob = 0.25
        s.drop_reply_prob = 0.25
        for m in (host, g1, g2):
            for i in range(4):
                self.deposit(m, m.give("bolts", 10 + i), i, 0)
        s.settle(600)
        total = squad_units([host, g1, g2], "bolts")
        self.assertEqual(total, 3 * (10 + 11 + 12 + 13))
        # v1.4.0: deposits join stacks of 50, so fewer entries than deposits; every unit is in
        self.assertEqual(sum(int(e["loot"]["quantity"]) for e in host.ledger_entries()), total)
        self.assertGreaterEqual(len(host.ledger_entries()), 3)
        # everyone withdraws everything they see, concurrently
        for m in (host, g1, g2):
            self.open_shared(m)
        for page in range(5):
            for e in list(host.view(page)):
                for m in (g1, g2, host):
                    m.click(*page_btn(page))
                    m.click(*cell(int(e[4]), int(e[5])))
        s.settle(900)
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g1, g2], "bolts"), total)

    def test_session_end_mid_put_resolves_with_same_host_later(self):
        s, host, (g,) = self.coop()
        s.end_session_after_handler_next = 1
        self.deposit(g, g.give("bolts", 7))
        s.run(3.0)
        self.assertFalse(s.active)
        self.assertEqual(len(host.ledger_entries()), 1)  # applied
        self.assertEqual(len(g.journal()), 1)  # unresolved on the guest
        self.assertEqual(squad_units([host, g], "bolts"), 14)  # counted twice while unresolved
        # solo for a while: the guest's own stash must not get it
        s.run(5.0)
        self.assertEqual(g.ledger_entries(), [])
        s.start(host, [g])
        s.settle()
        self.assertEqual(g.journal(), [])
        self.assertEqual(len(host.ledger_entries()), 1)
        self.assertEqual(squad_units([host, g], "bolts"), 7)

    def test_session_end_mid_take_then_rejoin(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g.view(0)[0]
        s.end_session_after_handler_next = 1
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(3.0)
        self.assertEqual(host.ledger_entries()[0]["hc"], g.g("ss_client")["cid"])
        s.start(host, [g])
        s.settle()
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(len(g.bag), 1)
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_pending_for_other_host_does_not_block(self):
        s = Session()
        h1 = self.mk("H1", s)
        h2 = self.mk("H2", s)
        g = self.mk("G", s)
        s.run(1.0)
        s.start(h1, [g])
        s.run(2.0)
        s.drop_request_next = 100  # h1 never hears the guest
        self.deposit(g, g.give("bolts", 3))
        s.run(2.0)
        s.end()
        s.drop_request_next = 0
        s.run(1.0)
        s.start(h2, [g])
        s.run(2.0)
        self.deposit(g, g.give("bandage", 2))
        s.run(5.0)
        self.assertEqual([e["loot"]["item"] for e in h2.ledger_entries()], ["bandage"])
        self.assertEqual(len(g.journal()), 1)  # the bolts wait for H1
        s.end()
        s.run(1.0)
        s.start(h1, [g])
        s.settle()
        self.assertEqual([e["loot"]["item"] for e in h1.ledger_entries()], ["bolts"])
        self.assertEqual(squad_units([h1, h2, g], "bolts"), 3)

    def test_host_full_gives_item_back_partially(self):
        # the guest's view still shows room when it deposits; the host is full and refuses;
        # the item comes back in stacks that fit, the rest waits in the journal
        s, host, (g,) = self.coop()
        s.latency = 1.0  # the guest hears of the fill only after it deposits
        self.fill(host)
        self.assertEqual(len(host.ledger_entries()), 440)
        g.stack_override["bolts"] = 100
        loot = g.give("bolts", 100)
        self.deposit(g, loot)
        g.bag_cells = 1
        del g.stack_override["bolts"]
        s.run(4.0)
        self.assertEqual([l["quantity"] for l in g.bag], [50])
        self.assertEqual(g.units("bolts"), 100)  # 50 in the bag, 50 waiting in the journal
        g.bag_cells = 88
        s.run(10.0)
        self.assertEqual(sorted(l["quantity"] for l in g.bag), [50, 50])
        self.assertEqual(g.journal(), [])


class RollbackTests(Base):
    def test_spent_withdrawal_is_not_paid_again_after_guest_rollback(self):
        # Codex finding 1: guest saves with a take pending, settles it (adds 0, bag full), the
        # item goes to another player, the guest crashes back to the pending take.
        s, host, (g1, g2) = self.coop(2)
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g1.view(0)[0]
        g1.bag_cells = 0
        s.drop_reply_next = 1  # the take's answer is lost: the record stays "send"
        self.open_shared(g1)
        g1.click(*cell(int(v[4]), int(v[5])))
        s.run(0.5)
        g1.save()  # saved with the take pending
        s.settle()  # retried: added 0, settled
        self.assertEqual(host.ledger_entries()[0]["hc"], "")
        self.open_shared(g2)
        g2.click(*cell(int(v[4]), int(v[5])))
        s.settle()
        self.assertEqual(len(g2.bag), 1)
        g1.bag_cells = 88
        g1.crash()
        s.join(g1)
        s.settle()
        self.assertEqual(squad_units([host, g1, g2], "ak74"), 1)
        self.assertEqual(g1.bag, [])

    def test_refused_deposit_recovered_then_rollback(self):
        # Codex finding 2: the guest saves with a deposit pending, the host refuses it, the item
        # comes back, the guest plays on, then crashes back to the pending deposit: the item must
        # come back once more (the host replays its refusal), never vanish.
        s, host, (g,) = self.coop()
        host.unknown_items.add("bolts")  # the host's game does not know this item
        s.drop_reply_next = 1
        self.deposit(g, g.give("bolts", 9))
        s.run(0.5)
        self.assertEqual(g.bag, [])
        g.save()  # saved: item out of the bag, deposit pending
        s.settle(60)
        self.assertEqual(g.units("bolts"), 9)  # given back
        self.assertEqual(host.ledger_entries(), [])
        for i in range(20):  # play on: more transfers (fewer than the 64 receipts kept)
            self.deposit(g, g.give("bandage", 1), i % 8, i // 8)
        s.settle()
        g.crash()
        self.assertEqual(g.units("bolts"), 9)  # pending again, counted in the journal
        s.join(g)
        s.settle()
        self.assertEqual(g.units("bolts"), 9)
        self.assertEqual(sum(l["quantity"] for l in g.bag if l["item"] == "bolts"), 9)
        self.assertFalse(any(e["loot"]["item"] == "bolts" for e in host.ledger_entries()))

    def test_restored_hold_is_settled_once_by_receipt(self):
        # Codex finding 4: the host crashes back to a save where an entry is still held for an
        # old withdrawal. The guest's receipt settles exactly that hold (no second payout), then
        # its newer withdrawal (which the host forgot) is served from what is left.
        s, host, (g,) = self.coop()
        host.stack_override["bolts"] = 10
        g.stack_override["bolts"] = 3
        self.deposit(host, host.give("bolts", 10))
        s.settle()
        v = g.view(0)[0]
        g.bag_cells = 1
        s.drop_reply_next = 1
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.5)
        self.assertNotEqual(host.ledger_entries()[0]["hc"], "")
        host.save()  # saved while held for the first withdrawal
        s.settle(60)  # the guest retries, gets 3, settles
        self.assertEqual(host.ledger_entries()[0]["loot"]["quantity"], 7)
        g.bag_cells = 88
        g.stack_override["bolts"] = 2
        s.drop_reply_next = 1
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.5)  # second withdrawal held on the host, answer lost
        host.crash()  # back to: 10 held for the first withdrawal
        s.run(1.0)
        s.start(host, [g])
        s.settle(60)
        self.assertEqual([e for e in host.ledger_entries() if e["hc"] != ""], [])
        self.assertEqual(squad_units([host, g], "bolts"), 10)

    def test_host_rollback_orphan_hold_is_settled_by_receipt(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        v = g.view(0)[0]
        s.drop_reply_next = 1
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.5)  # take applied on the host (held), answer lost
        host.save()  # host saved with the item held
        s.settle(60)  # guest retries, gets it, settles
        self.assertEqual(len(g.bag), 1)
        g.save()
        host.crash()  # host back to "held by g"
        self.assertEqual(len(host.ledger_entries()), 1)
        s.run(1.0)
        s.start(host, [g])
        s.settle()
        # the guest's receipt settles the restored hold: no second copy appears
        self.assertEqual(host.ledger_entries(), [])
        self.assertEqual(squad_units([host, g], "ak74"), 1)

    def test_guest_rollback_after_take_releases_hold(self):
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        g.save()  # nothing pending
        v = g.view(0)[0]
        s.drop_reply_next = 1
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.run(0.5)  # host holds it for g; g has no answer yet
        g.crash()  # g back to before the take: no record
        s.join(g)
        s.settle()
        e = host.ledger_entries()
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]["hc"], "")
        self.assertEqual(squad_units([host, g], "ak74"), 1)


class LimitTests(Base):
    def test_full_stash_state_fits_in_64kb_worst_case(self):
        import zsmock
        long_id = "m" * 64  # longest id accepted (vanilla ids are at most 42 characters)
        zsmock.ITEMS[long_id] = (1, 1, 99999, False, True)
        try:
            s, host, (g,) = self.coop()
            host.files["ledger"]["next"] = 9999990  # 7-digit item numbers
            host.env.globals["ss_led"]["next"] = 9999990.0
            host.open_stash()
            host.frame()
            for i in range(5 * 88):
                loot = host.give(long_id, 99999, durability=33.3333333333)
                host.fire("item_action", loot, "shared_stash_coop.put")
            s.settle()
            self.assertEqual(len(host.ledger_entries()), 440)
            # every entry held at once (the "h" flag) as well
            for e in host.env.globals["ss_led"]["pages"]:
                for x in e:
                    x["hc"] = "c" + "f" * 20
            host.env.call("SsPublish", True)
            s.run(1.0)
            print("\n  full-stash shared state, worst case: %d bytes of 65536" % s.max_state_bytes)
            self.assertLess(s.max_state_bytes, 64 * 1024)
            self.assertFalse(any("could not be shared" in x for x in host.logs))
            self.assertEqual(sum(len(g.view(p)) for p in range(5)), 440)
        finally:
            del zsmock.ITEMS[long_id]

    def test_overlong_item_id_refused_before_take(self):
        import zsmock
        long_id = "m" * 65
        zsmock.ITEMS[long_id] = (1, 1, 1, False, False)
        try:
            s, a = self.solo()
            loot = a.give(long_id)
            self.deposit(a, loot)
            s.run(1.0)
            self.assertIn(loot, a.bag)
            self.assertEqual(self.entries(a), [])
        finally:
            del zsmock.ITEMS[long_id]

    def test_map_generated_in_hub_keeps_the_action(self):
        s, a = self.solo()
        a.fire("map_generated", "hub", None, True)
        self.assertIn(("shared_stash_coop.put", "*"), a.actions)
        a.in_hub = False
        a.fire("map_generated", "forest", None, True)
        self.assertNotIn(("shared_stash_coop.put", "*"), a.actions)

    def test_no_writes_across_saves(self):
        # The guest has a deposit pending in save A, quits to the menu, loads save B and joins
        # the same host: save A's deposit must not be sent (save B never gave up the item), and
        # nothing of A may be written into B. Back in save A, the deposit completes.
        s, host, (g,) = self.coop()
        s.drop_request_next = 100
        self.deposit(g, g.give("bolts", 4))
        s.run(1.0)
        g.save()
        save_a = g.saved
        self.assertEqual(len(g.journal()), 1)
        g.to_menu()
        s.run(2.0)  # timers pause in the menu: nothing notices yet
        pending = save_a[0]["journal"][0]["o"]
        # a late answer for save A's op while no save is loaded touches no FileData
        g.env.call("SsOnResult", {"ok": True, "o": pending, "u": 1.0}, True)
        s.drop_request_next = 0
        g.load_save(({}, [], [[], [], []]))  # save B
        s.join(g)
        s.settle()
        self.assertEqual(g.journal(), [])
        self.assertNotEqual(g.files["client"]["cid"], save_a[0]["client"]["cid"])
        self.assertEqual(host.ledger_entries(), [])  # A's deposit was not sent from B
        g.to_menu()
        s.run(1.0)
        g.load_save(save_a)
        s.join(g)
        s.settle()
        self.assertEqual(g.journal(), [])
        self.assertEqual([e["loot"]["item"] for e in host.ledger_entries()], ["bolts"])
        self.assertEqual(squad_units([host, g], "bolts"), 4)

    def test_save_switch_without_menu_event_is_noticed_by_the_timer(self):
        # no event marks the switch: the next timer tick (or any action) checks the save
        s, a = self.solo()
        a.save()
        old = a.g("ss_client")["cid"]
        a.files = {}  # another save's FileData, swapped under the mod
        s.run(1.0)
        self.assertNotEqual(a.g("ss_client")["cid"], old)
        self.assertEqual(a.files["client"]["cid"], a.g("ss_client")["cid"])

    def test_host_rollback_after_withdrawal_duplicates_documented_limit(self):
        # Stated limit (README): a host that loses progress after a withdrawal gets the item
        # back in its stash while the player keeps theirs. Measured here, not assumed.
        s, host, (g,) = self.coop()
        self.deposit(host, host.give("ak74"))
        s.settle()
        host.save()
        v = g.view(0)[0]
        self.open_shared(g)
        g.click(*cell(int(v[4]), int(v[5])))
        s.settle()
        self.assertEqual(len(g.bag), 1)
        self.assertEqual(host.ledger_entries(), [])
        host.crash()
        self.assertEqual(squad_units([host, g], "ak74"), 2)

    def test_guest_rollback_after_deposit_duplicates_documented_limit(self):
        s, host, (g,) = self.coop()
        g.give("ak74")
        g.save()  # saved with the rifle in the bag
        self.deposit(g, g.bag[0])
        s.settle()
        host.save()
        self.assertEqual(len(host.ledger_entries()), 1)
        g.crash()  # back to the rifle in the bag
        self.assertEqual(squad_units([host, g], "ak74"), 2)


class NoShortCircuitSolo(SoloTests):
    STRICT = True


class NoShortCircuitCoop(CoopTests):
    STRICT = True


class NoShortCircuitRollback(RollbackTests):
    STRICT = True


class NoShortCircuitLimits(LimitTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
