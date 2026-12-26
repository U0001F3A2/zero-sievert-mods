"""Filled containers, and presses in another mod's window (audit of 2026-12-26)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_mod import Base, cell  # noqa: E402

BOX = "container_scrap_material"


class FilledTests(Base):
    def test_filled_container_is_refused(self):
        for how in ("drop", "action"):
            s, a = self.solo()
            box = a.give(BOX, 1, container_amount=3000.0)
            if how == "drop":
                self.deposit(a, box)
            else:
                a.open_stash()
                a.frame()
                a.fire("item_action", box, "shared_stash_coop.put")
            s.run(1.0)
            self.assertEqual(a.ledger_entries(), [], how)
            self.assertEqual([l["container_amount"] for l in a.bag], [3000.0], how)

    def test_empty_container_goes_in_and_out(self):
        for kw in ({}, {"container_amount": 0.0}):
            s, a = self.solo()
            self.deposit(a, a.give(BOX, 1, **kw))
            s.run(1.0)
            self.assertEqual(len(a.ledger_entries()), 1)
            v = a.view(0)[0]
            a.click(*cell(int(v[4]), int(v[5])))
            s.run(1.0)
            self.assertEqual((len(a.bag), a.ledger_entries(), a.journal()), (1, [], []))

    def stored_box(self, m):
        """An empty box put in, then filled in the ledger: one an older version let in."""
        self.deposit(m, m.give(BOX, 1, container_amount=0.0))
        m.session.settle()
        for page in m.g("ss_led")["pages"]:
            for e in page:
                e["loot"]["container_amount"] = 3000.0
        m.ledger_entries()[0]["loot"]["container_amount"] = 3000.0

    def test_stored_filled_container_stays_whole(self):
        s, host, (g,) = self.coop()
        self.stored_box(host)
        for m in (g, host, g):
            self.open_shared(m)
            v = m.view(0)[0]
            m.click(*cell(int(v[4]), int(v[5])))
            s.run(3.0)
            self.assertEqual((m.bag, m.journal()), ([], []))
            e = host.ledger_entries()
            self.assertEqual((len(e), e[0]["loot"]["container_amount"], e[0]["hc"]), (1, 3000.0, ""))
            self.assertTrue(any("stays shared" in t for t, *_ in m.texts) or any("stays shared" in str(n) for n in m.notices))

    def press(self, lock):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        a.globals["mods_api5_ui_state"] = lock
        v = a.view(0)[0]
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        return s, a, v

    def test_press_in_another_mods_window(self):
        s, a, v = self.press({"lock_count": 1.0})
        self.assertEqual((a.bag, len(a.ledger_entries())), ([], 1))
        a.globals["mods_api5_ui_state"]["lock_count"] = 0.0      # that window closed: the page works again
        a.click(*cell(int(v[4]), int(v[5])))
        s.run(1.0)
        self.assertEqual((len(a.bag), a.ledger_entries()), (1, []))

    def test_the_press_that_closes_another_mods_window(self):
        s, a = self.solo()
        self.deposit(a, a.give("bandage", 2))
        s.run(1.0)
        v = a.view(0)[0]
        x, y = cell(int(v[4]), int(v[5]))
        a.globals["mods_api5_ui_state"] = {"lock_count": 1.0}
        a.mouse = [float(x), float(y), False]
        a.frame()
        a.globals["mods_api5_ui_state"]["lock_count"] = 0.0      # its mod drew first and let go on this press
        a.mouse[2] = True
        a.frame()
        a.mouse[2] = False
        a.frame()
        s.run(1.0)
        self.assertEqual((a.bag, len(a.ledger_entries())), ([], 1))
        a.click(x, y)                                            # the next one is ours
        s.run(1.0)
        self.assertEqual((len(a.bag), a.ledger_entries()), (1, []))

    def test_no_window(self):
        for state in ({"lock_count": 0.0}, {}, None):
            _, a, _ = self.press(state)
            self.assertEqual(len(a.bag), 1, state)


class NoShortCircuitFilled(FilledTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
