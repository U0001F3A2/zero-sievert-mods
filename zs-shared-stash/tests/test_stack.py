"""Stacking deposits (v1.4.0): a deposit tops up the shared stash's stacks of the same item.

Run:  python -B -m unittest discover -s tests -v
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zsmock  # noqa: E402
from zsmock import Machine, Session  # noqa: E402
from test_mod import Base, cell, page_btn, squad_units  # noqa: E402

OLD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "v1.3.1")


class OldMachine(Machine):
    """A machine running the last release (build/v1.3.1), to test a squad on mixed versions."""

    def boot(self):
        keep = zsmock.MOD_DIR
        zsmock.MOD_DIR = OLD_DIR
        try:
            Machine.boot(self)
        finally:
            zsmock.MOD_DIR = keep


def qty(e):
    return int(e["loot"]["quantity"])


def stacks(m, item):
    """(page, u, quantity) of every ledger entry of `item`, in ledger order."""
    led = m.files["ledger"]
    out = []
    for p, page in enumerate(led["pages"]):
        for e in page:
            if e["loot"]["item"] == item:
                out.append((p, int(e["u"]), qty(e)))
    return out


class StackBase(Base):
    def put(self, m, loot):
        """Deposit through the right-click action (SsDeposit), on the page the panel shows."""
        m.fire("item_action", loot, "shared_stash_coop.put")

    def to_page(self, m, i):
        self.open_shared(m)
        m.click(*page_btn(i))
        self.assertEqual(m.g("ss_page"), i)

    def two_page_stacks(self, s, host, m):
        """bandage 4 on page 0 (room 1) and 3 on page 1 (room 2), both on the host's ledger."""
        host.stack_override["bandage"] = 1
        self.to_page(m, 0)
        self.put(m, m.give("bandage", 4))
        s.run(1.0)
        self.to_page(m, 1)
        self.put(m, m.give("bandage", 3))
        s.run(1.0)
        host.stack_override["bandage"] = 5
        self.to_page(m, 0)
        self.assertEqual(stacks(host, "bandage"), [(0, 1, 4), (1, 2, 3)])

    def fill_with(self, m, host, item="bolts", leave=0):
        """Fill every free cell but `leave` with a 1x1 item the host can't stack (limit 1)."""
        host.stack_override[item] = 1
        m.open_stash()
        m.frame()
        n = 0
        while True:
            free = 5 * 88 - sum(e["w"] * e["h"] for e in host.ledger_entries())
            if free <= leave:
                break
            self.put(m, m.give(item, 1))
            m.session.run(0.3)
            n += 1
            self.assertLess(n, 500)
        return n


class SoloStacking(StackBase):
    def test_deposits_join_one_stack(self):
        s, a = self.solo()  # bandage: stack limit 5
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        self.assertEqual(stacks(a, "bandage"), [(0, 1, 4)])
        self.assertEqual([r[2] for r in a.view(0)], [4])
        self.assertEqual(a.bag, [])
        self.assertEqual(a.journal(), [])
        self.assertEqual(a.units("bandage"), 4)
        self.assertTrue(any("2 of them onto stacks there" in x for x in a.logs))

    def test_overflow_tops_up_then_makes_a_new_stack(self):
        s, a = self.solo()
        for q in (3, 4, 4):
            self.deposit(a, a.give("bandage", q))
            s.run(1.0)
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [5, 5, 1])
        self.assertEqual(a.units("bandage"), 11)
        self.assertEqual(a.g("ss_led")["next"], 4)

    def test_a_full_merge_takes_no_new_id(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 1))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 1))
        s.run(1.0)
        self.deposit(a, a.give("ak74", 1))
        s.run(1.0)
        us = sorted(int(e["u"]) for e in a.ledger_entries())
        self.assertEqual(us, [1, 2])

    def test_stack_limit_one_never_joins(self):
        s, a = self.solo()
        for _ in range(2):
            self.deposit(a, a.give("ak74", 1))
            s.run(1.0)
        self.assertEqual(len(stacks(a, "ak74")), 2)

    def test_stack_above_the_limit_is_not_grown(self):
        s, a = self.solo()
        a.stack_override["bandage"] = 1
        self.deposit(a, a.give("bandage", 7))
        s.run(1.0)
        a.stack_override["bandage"] = 5
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [7, 2])

    def test_stack_at_the_limit_is_not_grown(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 5))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 1))
        s.run(1.0)
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [5, 1])

    def test_other_durability_is_kept_apart(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2, durability=100))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2, durability=50))
        s.run(1.0)
        es = sorted((qty(e), e["loot"]["durability"]) for e in a.ledger_entries())
        self.assertEqual(es, [(2, 50.0), (2, 100.0)])
        self.assertTrue(any("kept apart from 1 stack(s) of bandage" in x for x in a.logs))

    def test_other_mod_data_is_kept_apart_both_ways(self):
        for first, second in (({"mod_data": {"k": 1}}, {}), ({}, {"mod_data": {"k": 1}}), ({"mod_data": {"k": 1}}, {"mod_data": {"k": 2}})):
            with self.subTest(first=first, second=second):
                s, a = self.solo()
                self.deposit(a, a.give("bandage", 2, **first))
                s.run(1.0)
                self.deposit(a, a.give("bandage", 2, **second))
                s.run(1.0)
                self.assertEqual(len(stacks(a, "bandage")), 2)
                self.assertEqual(a.units("bandage"), 4)

    def test_same_mod_data_joins(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2, mod_data={"k": [1, {"z": "a"}]}))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2, mod_data={"k": [1, {"z": "a"}]}))
        s.run(1.0)
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [4])
        self.assertEqual(a.ledger_entries()[0]["loot"]["mod_data"], {"k": [1, {"z": "a"}]})

    def test_unknown_field_must_match(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2, odd_field=3))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        self.assertEqual(len(stacks(a, "bandage")), 2)

    def test_where_and_seen_fields_do_not_stop_a_join_and_the_stack_keeps_its_own(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2, seen=True, created_from_player=False))
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2, seen=False, created_from_player=True, page=3.0, min_level=2.0, rotation=1.0))
        s.run(1.0)
        es = a.ledger_entries()
        self.assertEqual(len(es), 1)
        self.assertEqual(qty(es[0]), 4)
        self.assertIs(es[0]["loot"]["seen"], True)
        self.assertIs(es[0]["loot"]["created_from_player"], False)
        self.assertNotIn("page", es[0]["loot"])

    def test_drop_on_a_stack_tops_that_one_up_first(self):
        s, a = self.solo()
        a.stack_override["bandage"] = 1  # two separate stacks of 2
        self.deposit(a, a.give("bandage", 2), 0, 0)
        s.run(1.0)
        self.deposit(a, a.give("bandage", 2), 3, 0)
        s.run(1.0)
        a.stack_override["bandage"] = 5
        self.deposit(a, a.give("bandage", 2), 3, 0)
        s.run(1.0)
        self.assertEqual([r[1:] for r in stacks(a, "bandage")], [(1, 2), (2, 4)])

    def test_withdraw_after_a_join_gets_every_unit(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2), 2, 2)
        s.run(1.0)
        self.deposit(a, a.give("bandage", 3))
        s.run(1.0)
        a.click(*cell(2, 2))
        s.run(1.0)
        self.assertEqual(a.ledger_entries(), [])
        self.assertEqual(sum(int(l["quantity"]) for l in a.bag if l["item"] == "bandage"), 5)
        self.assertEqual(a.units("bandage"), 5)

    def test_a_stack_too_big_to_send_is_not_grown(self):
        s, a = self.solo()
        a.stack_override["bandage"] = 20
        base = {"item": "bandage", "quantity": 9.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0, "big": ""}
        n = 2500 - len(json.dumps(base, ensure_ascii=False))
        self.deposit(a, a.give("bandage", 9, big="x" * n))
        s.run(1.0)
        self.assertEqual(len(json.dumps(a.ledger_entries()[0]["loot"], ensure_ascii=False)), 2500)
        self.deposit(a, a.give("bandage", 1, big="x" * n))
        s.run(1.0)
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [9, 1])
        # both still come out
        a.click(*cell(0, 0))
        s.run(1.0)
        a.click(*cell(1, 0))
        s.run(1.0)
        self.assertEqual(a.ledger_entries(), [])
        self.assertEqual(a.units("bandage"), 10)


class FullStashStacking(StackBase):
    def test_full_stash_still_takes_what_a_stack_can_hold_from_a_guest(self):
        s, host, (g,) = self.coop()
        self.open_shared(g)
        self.put(g, g.give("bandage", 2))
        s.run(1.0)
        self.fill_with(g, host)
        s.run(2.0)
        self.put(g, g.give("bandage", 3))
        s.run(2.0)
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [5])
        self.assertFalse(any("full" in x for x in g.notices))
        self.assertEqual(squad_units([host, g], "bandage"), 5)

    def test_full_stash_refuses_a_deposit_that_only_partly_fits_and_changes_nothing(self):
        s, host, (g,) = self.coop()
        self.open_shared(g)
        self.put(g, g.give("bandage", 4))
        s.run(1.0)
        self.fill_with(g, host)
        s.run(2.0)
        before = json.dumps(host.files["ledger"]["pages"], sort_keys=True)
        views = [json.dumps(host.view(p)) for p in range(5)]
        self.put(g, g.give("bandage", 3))
        s.run(3.0)
        self.assertEqual(json.dumps(host.files["ledger"]["pages"], sort_keys=True), before)
        self.assertEqual([json.dumps(host.view(p)) for p in range(5)], views)
        self.assertEqual(sum(int(l["quantity"]) for l in g.bag if l["item"] == "bandage"), 3)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "bandage"), 7)
        self.assertTrue(any("put refused: full" in x for x in g.logs))


class SharingFailures(StackBase):
    def fail_share(self, s, keys):
        real = s.state_set
        hits = []

        def state_set(m, key, value):
            if key in keys and value is not None:
                hits.append(key)
                return False
            return real(m, key, value)

        s.state_set = state_set
        return real, hits

    def check_rollback(self, depositor_is_guest, fail_key, q):
        s, host, (g,) = self.coop()
        m = g if depositor_is_guest else host
        self.two_page_stacks(s, host, m)
        before = json.dumps(host.files["ledger"]["pages"], sort_keys=True)
        views = [json.dumps(host.view(p)) for p in range(5)]
        gviews = [json.dumps(g.view(p)) for p in range(5)]
        real, hits = self.fail_share(s, {fail_key})
        self.put(m, m.give("bandage", q))
        s.run(3.0)
        self.assertTrue(hits, "the failing page was never shared")
        s.state_set = real
        s.run(3.0)
        self.assertEqual(json.dumps(host.files["ledger"]["pages"], sort_keys=True), before)
        self.assertEqual(json.dumps(host.g("ss_led")["pages"], sort_keys=True), before)
        self.assertEqual([json.dumps(host.view(p)) for p in range(5)], views)
        self.assertEqual([json.dumps(g.view(p)) for p in range(5)], gviews)
        # a new entry's id is used up even when it is undone (q > 3 makes one)
        self.assertEqual(host.g("ss_led")["next"], 4 if q > 3 else 3)
        self.assertEqual(sum(int(l["quantity"]) for l in m.bag if l["item"] == "bandage"), q)
        self.assertEqual(squad_units([host, g], "bandage"), 7 + q)
        self.assertTrue(any("put refused: full" in x for x in m.logs))

    def test_rollback_when_the_first_page_cannot_be_shared(self):
        for guest in (True, False):
            with self.subTest(guest=guest):
                self.check_rollback(guest, "p0", 3)

    def test_rollback_when_the_second_page_cannot_be_shared(self):
        for guest in (True, False):
            with self.subTest(guest=guest):
                self.check_rollback(guest, "p1", 3)

    def test_rollback_of_a_join_with_a_new_stack(self):
        # 1 onto page 0, 2 onto page 1, 1 in a new stack on page 0
        for key in ("p0", "p1"):
            with self.subTest(key=key):
                self.check_rollback(True, key, 4)

    def test_a_join_across_pages_shares_both(self):
        s, host, (g,) = self.coop()
        self.two_page_stacks(s, host, g)
        self.put(g, g.give("bandage", 4))
        s.run(2.0)
        self.assertEqual(stacks(host, "bandage"), [(0, 1, 5), (0, 3, 1), (1, 2, 5)])
        self.assertEqual(sorted(r[2] for p in range(5) for r in g.view(p) if r[1] == "bandage"), [1, 5, 5])
        self.assertEqual(squad_units([host, g], "bandage"), 11)


class CoopStacking(StackBase):
    def test_lost_reply_does_not_add_twice(self):
        s, host, (g,) = self.coop()
        self.open_shared(g)
        self.put(g, g.give("bandage", 2))
        s.run(1.0)
        s.drop_reply_next = 1
        self.put(g, g.give("bandage", 2))
        s.settle()
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [4])
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "bandage"), 4)

    def test_a_stack_being_taken_is_not_joined(self):
        s, host, (g,) = self.coop()
        self.open_shared(host)
        self.put(host, host.give("bandage", 2))
        s.run(1.0)
        self.open_shared(g)
        x, y = g.view(0)[0][4], g.view(0)[0][5]
        s.drop_reply_next = 1  # the take is held at the host, its answer lost for now
        g.click(*cell(int(x), int(y)))
        s.run(0.5)
        self.assertEqual(host.view(0)[0][8], "h")
        self.put(host, host.give("bandage", 2))
        s.run(0.5)
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [2, 2])
        s.settle()
        self.assertEqual(sum(int(l["quantity"]) for l in g.bag if l["item"] == "bandage"), 2)
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [2])
        self.assertEqual(squad_units([host, g], "bandage"), 4)

    def test_guest_sees_the_joined_stack(self):
        s, host, (g,) = self.coop()
        self.open_shared(host)
        self.put(host, host.give("bandage", 3))
        s.run(1.0)
        self.open_shared(g)
        self.put(g, g.give("bandage", 1))
        s.run(1.0)
        self.assertEqual([(r[1], r[2]) for r in g.view(0)], [("bandage", 4)])

    def test_host_limit_decides(self):
        s, host, (g,) = self.coop()
        g.stack_override["bandage"] = 50  # the guest's own limit is not the host's
        self.open_shared(g)
        for q in (4, 4):
            self.put(g, g.give("bandage", q))
            s.run(1.0)
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [5, 3])
        g.click(*cell(0, 0))
        s.settle()
        self.assertEqual(squad_units([host, g], "bandage"), 8)


class CodexRound1(StackBase):
    def test_a_rollback_that_cannot_be_shared_back_never_gives_its_id_again(self):
        s, host, (g,) = self.coop()
        self.two_page_stacks(s, host, g)
        real = s.state_set
        p0 = [0]

        def state_set(m, key, value):
            if value is not None and key == "p1":
                return False
            if value is not None and key == "p0":
                p0[0] += 1
                if p0[0] > 1:
                    return False  # shared once, then not put back
            return real(m, key, value)

        s.state_set = state_set
        self.put(g, g.give("bandage", 4))  # 1 + 2 onto the stacks, 1 in a new entry (3) on page 0
        s.run(1.0)
        self.assertIn(3, [int(r[0]) for r in host.view(0)], "no stale entry: the case was not reached")
        self.assertEqual(host.g("ss_led")["next"], 4)
        s.state_set = real
        self.put(g, g.give("ak74", 1))
        s.run(2.0)
        self.assertEqual([int(e["u"]) for e in host.ledger_entries() if e["loot"]["item"] == "ak74"], [4])
        s.run(10.0)  # the page goes out again: views match the ledger
        led = sorted((int(e["u"]), qty(e)) for e in host.ledger_entries())
        self.assertEqual(sorted((int(r[0]), int(r[2])) for p in range(5) for r in g.view(p)), led)
        self.assertEqual(squad_units([host, g], "bandage"), 7 + 4)

    def test_size_check_counts_every_stored_key(self):
        s, a = self.solo()
        a.stack_override["bandage"] = 20
        lid = a.files["ledger"]["lid"]
        h = a.handlers["shared_stash_coop:op"]
        cid = a.g("ss_client")["cid"]
        base = {"item": "bandage", "quantity": 9.0, "durability": 100.0, "placement": "player inventory", "big": ""}
        n = 2500 - len(json.dumps(base, ensure_ascii=False))

        def op(o, k, **kw):
            args = {"lid": lid, "cid": cid, "o": o, "k": k}
            args.update(kw)
            return a.env.call(h, 1.0, args)

        r1 = op("o1", "put", page=0.0, x=-1.0, y=-1.0, loot=dict(base, big="x" * n))
        r2 = op("o2", "put", page=0.0, x=-1.0, y=-1.0, loot=dict(base, quantity=1.0, big="x" * n))
        self.assertTrue(r1["ok"] and r2["ok"], (r1, r2))
        self.assertEqual([r[2] for r in stacks(a, "bandage")], [9, 1])
        r3 = op("o3", "take", u=1.0)
        self.assertTrue(r3["ok"], r3)

    def test_a_drop_over_two_stacks_joins_the_one_it_covers_most(self):
        s, a = self.solo()
        a.stack_override["ak74"] = 1
        self.deposit(a, a.give("ak74", 1), 1, 0)  # pointer on cell 1: placed at (0, 0)
        s.run(1.0)
        self.deposit(a, a.give("ak74", 1), 5, 0)  # placed at (4, 0)
        s.run(1.0)
        self.assertEqual(sorted((e["x"], e["y"]) for e in a.ledger_entries()), [(0, 0), (4, 0)])
        a.stack_override["ak74"] = 5
        self.deposit(a, a.give("ak74", 1), 4, 0)  # drawn at (3, 0): 2 cells over the left, 6 over the right
        s.run(1.0)
        self.assertEqual([r[1:] for r in stacks(a, "ak74")], [(1, 1), (2, 2)])

    def test_ghost_shows_a_fit_over_a_stack_its_footprint_covers(self):
        s, a = self.solo()
        a.stack_override["ak74"] = 5
        self.deposit(a, a.give("ak74", 1), 5, 0)  # at (4, 0)
        s.run(1.0)
        f = a.g("SsViewStackFor")
        loot = {"item": "ak74", "quantity": 1.0, "durability": 100.0}
        self.assertTrue(a.env.call(f, loot, 0.0, 3.0, 0.0, 4.0, 2.0))
        self.assertFalse(a.env.call(f, loot, 0.0, 0.0, 0.0, 4.0, 2.0))
        self.assertFalse(a.env.call(f, dict(loot, durability=50.0), 0.0, 3.0, 0.0, 4.0, 2.0))


class StrictCodexRound1(CodexRound1):
    STRICT = True


class MixedVersions(StackBase):
    def mixed(self, host_cls, guest_cls):
        s = Session()
        host = host_cls("Host", s, strict_and_or=self.STRICT)
        host.fire("enter_hub")
        g = guest_cls("G1", s, strict_and_or=self.STRICT)
        g.fire("enter_hub")
        s.run(1.0)
        s.start(host, [g])
        s.run(2.0)
        return s, host, g

    def test_old_guest_deposits_join_on_a_new_host(self):
        s, host, g = self.mixed(Machine, OldMachine)
        self.assertIn("loaded v1.3.1", " ".join(g.logs))
        self.open_shared(g)
        for q in (2, 2):
            self.put(g, g.give("bandage", q))
            s.run(1.0)
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [4])
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "bandage"), 4)

    def test_new_guest_on_an_old_host_gets_a_refused_join_back(self):
        s, host, g = self.mixed(OldMachine, Machine)
        self.open_shared(g)
        self.put(g, g.give("bandage", 2))
        s.run(1.0)
        self.fill_with(g, host)
        s.run(2.0)
        self.put(g, g.give("bandage", 2))  # a stack could take it, but this host doesn't stack
        s.settle()
        self.assertEqual([r[2] for r in stacks(host, "bandage")], [2])
        self.assertEqual(sum(int(l["quantity"]) for l in g.bag if l["item"] == "bandage"), 2)
        self.assertEqual(g.journal(), [])
        self.assertEqual(squad_units([host, g], "bandage"), 4)


class StrictSoloStacking(SoloStacking):
    STRICT = True


class StrictSharingFailures(SharingFailures):
    STRICT = True


class StrictCoopStacking(CoopStacking):
    STRICT = True


class StrictFullStashStacking(FullStashStacking):
    STRICT = True


class StrictMixedVersions(MixedVersions):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
