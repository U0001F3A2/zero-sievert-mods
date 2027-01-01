"""python -B -m unittest discover -s tests"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hideout import AMMO, FORGE, GARDEN, GYM, HOLDS, LIMIT, SCAV, SIZE, Hideout, row  # noqa: E402

FULL = lambda item="tape": [row(item, 1, c) for c in range(88)]
ALL = {FORGE: 2, GARDEN: 1, AMMO: 1, SCAV: 1, GYM: 1}


class Collect(unittest.TestCase):
    def go(self, **k): return Hideout(**k).enter().run().check()

    def test_all_modules_by_themselves(self):
        g = self.go(tabs=[[]], modules=ALL, out={FORGE: [("scrap", 30), ("scrap", 30)], GARDEN: [("food", 5)], AMMO: [("shell", 9)], SCAV: [("gun", 1), ("vest", 1)]})
        self.assertEqual(g.total(), {"scrap": 60, "food": 5, "shell": 9, "gun": 1, "vest": 1})
        self.assertEqual(sum(map(len, g.store().values())), 0)
        self.assertEqual(g.save["general"]["taken"], {"8": True, "9": True, "10": True, "11": True})
        self.assertEqual((len(g.made), len(g.loot), len([i for i in g.insts if "alarm" in i])), (4, 0, 0))
        self.assertTrue(all(not c["visible"] for c in g.made))
        self.assertEqual(g.notices, ["Auto Collect: 76 items stored in your stash."]); self.assertGreater(g.saves, 0)

    def test_once_a_day(self):
        g = self.go(tabs=[[]]); g.run(); g.leave(); g.enter().run(); self.assertEqual(g.total("scrap"), 10)
        g.day(); g.run(); self.assertEqual(g.total("scrap"), 20); self.assertEqual(len(g.tab()), 1)

    def test_taken_with_f_stays_the_players(self):
        g = Hideout(tabs=[[]]).enter(); g.press_f(FORGE); g.run(); self.assertEqual(g.total(crates=False), {}); self.assertEqual(g.total("scrap"), 10)

    def test_f_while_the_crate_is_made(self):
        for n in range(8, 18):
            g = Hideout(tabs=[[]]).enter().frame(n); g.press_f(FORGE); g.run()
            self.assertEqual(g.total("scrap"), 10 if not g.press_f(FORGE) else -1, n)

    def test_order_box_stack_space(self):
        g = self.go(tabs=[[row("scrap", 45, 0)], [row("box", 1, 0, container_amount=1000), row("scrap", 49, 20)]])
        self.assertEqual(g.tab(1)[0]["container_amount"], 1010); self.assertEqual(g.tab(0)[0]["quantity"], 45)
        g = self.go(tabs=[[row("box", 1, 0, container_amount=99996)], [row("scrap", 47, 20)]])
        self.assertEqual((g.tab(0)[0]["container_amount"], g.tab(1)[0]["quantity"]), (99999, 50)); self.assertEqual(g.tab(0)[1]["quantity"], 4)
        g = self.go(tabs=[[row("scrap", 45, 3)], [row("scrap", 44, 20)]])
        self.assertEqual((g.tab(0)[0]["quantity"], g.tab(1)[0]["quantity"]), (50, 49))

    def test_new_place_first_free_tab_and_turned(self):
        g = self.go(tabs=[FULL(), None, []]); self.assertEqual(len(g.tab(1)), 1)
        keep = [row("tape", 1, c) for c in range(88) if c % 8 > 1 or c > 31]
        g = self.go(tabs=[keep], modules={SCAV: 1}, out={SCAV: [("gun", 1)]}); self.assertEqual(g.tab()[-1]["rotation"], 90)

    def test_turned_items_on_a_tab_take_their_turned_cells(self):
        # a gun lying turned covers 2 x 4 cells from the corner
        g = self.go(tabs=[[dict(row("gun", 1, 0), rotation=90)]], modules={SCAV: 1}, out={SCAV: [("tape", 1)] * 9})
        self.assertEqual(len(g.tab()), 10); taken = {(int(r["x"] // 16), int(r["y"] // 16)) for r in g.tab()[1:]}
        self.assertIn((2, 0), taken); self.assertFalse(taken & {(0, 1), (1, 1)})

    def test_interrupted_move_still_reports_and_packs(self):
        g = Hideout(tabs=[FULL() for _ in range(14)] + [[]], out={FORGE: [("scrap", 9)] * 5}).enter()
        while not any("collected" in l for l in g.logs): g.frame()
        while g.total("scrap") - sum(r["quantity"] for r in g.store().get("8", [])) < 9: g.frame()
        g.inv = True; g.frame(2); g.inv = False; g.run(); self.assertEqual(g.notices, ["Auto Collect: 45 items stored in your stash."])
        g = Hideout(tabs=[FULL() for _ in range(14)], out={FORGE: [("vest", 1)] * 20}).enter()
        while not any("collected" in l for l in g.logs): g.frame()
        g.frame(3); g.inv = True; g.frame(2); g.inv = False; g.run().check()
        self.assertEqual(len(g.store()["8"]), 14); self.assertIn("6 items lost", g.notices[-1])

    def test_rows_keep_everything(self):
        mods = {"scope": "x"}; old = row("gun", 1, 0, ammo_id="a", mods={"grip": "y"}); before = dict(old)
        g = self.go(tabs=[[old]], modules={SCAV: 1}, out={SCAV: [("gun", 1, dict(durability=37, ammo_id="b", mods=mods, ammo_quantity=3))]})
        self.assertEqual(dict(g.tab()[0]), before); new = g.tab()[1]
        self.assertEqual((new["durability"], new["mods"], new["ammo_quantity"]), (37, mods, 3))

    def test_unlike_things_do_not_stack(self):
        rows = [row("scrap", 5, 0, durability=50), row("scrap", 5, 1, mod_data={"k": 1}), row("scrap", 5, 2, created_from_player=True)]
        g = self.go(tabs=[rows]); self.assertEqual([r["quantity"] for r in g.tab()], [5, 5, 5, 10])
        g = self.go(tabs=[[row("scrap", 5, 1, mod_data={"k": 1}), row("box", 1, 8)]], out={FORGE: [("scrap", 10, dict(mod_data={"k": 1}))]})
        self.assertEqual((g.tab()[0]["quantity"], g.tab()[1].get("container_amount")), (15, None))
        g = self.go(tabs=[[row("scrap", 5, 1, mod_data={"__r3b": {}})]]); self.assertEqual(g.tab()[0]["quantity"], 15)

    def test_stash_full_waits_then_moves(self):
        g = self.go(tabs=[FULL()]); self.assertEqual(g.total("scrap"), 10); self.assertEqual(len(g.store()["8"]), 1)
        self.assertEqual(g.notices, ["Stash full: 10 items wait in the modules."])
        g.day(); g.run(); self.assertEqual([r["quantity"] for r in g.store()["8"]], [20]); n = len(g.notices)
        g.frame(3000); self.assertEqual(len(g.notices), n)               # no nagging
        g.reload().run(); self.assertEqual(g.total("scrap"), 20)
        g.inv = True; g.frame(5); g.save["chest"]["chest_0"]["items"].pop(7); g.inv = False; g.frame(40)
        self.assertEqual(g.tab()[-1]["quantity"], 20); self.assertEqual(g.store()["8"], []); g.check()

    def test_room_made_without_the_inventory(self):
        g = self.go(tabs=[FULL()]); g.save["chest"]["chest_0"]["items"].pop(); g.frame(700); self.assertEqual(len(g.store()["8"]), 0)

    def test_module_full_loses_only_the_rest(self):
        g = Hideout(tabs=[FULL()], out={FORGE: [("vest", 1)] * 3 + [("scrap", 40)]}).enter().run()
        for _ in range(14): g.day(); g.run().check()
        s = g.store()["8"]; self.assertEqual(sum(r["item"] == "vest" for r in s), 12); self.assertIn("items lost", g.notices[-1])
        self.assertEqual(g.total("scrap") % 40, 0); self.assertEqual(sum(SIZE.get(r["item"], (1, 1))[0] * SIZE.get(r["item"], (1, 1))[1] for r in s) <= 88, True)
        self.assertEqual(g.total("scrap"), 600)                           # small stacks still fit beside the vests

    def test_inventory_open_waits_and_resumes(self):
        g = Hideout(tabs=[[], []], modules=ALL, out={FORGE: [("scrap", 50)] * 20, SCAV: [("vest", 1)] * 6}).enter(); rnd = random.Random(1)
        for _ in range(60):
            g.inv = True; a = g.total(crates=False); g.frame(3); self.assertEqual(a, g.total(crates=False)); g.inv = False; g.frame(rnd.randint(8, 24))
        g.run().check(); self.assertEqual(g.total(), {"scrap": 1000, "vest": 6}); self.assertEqual(sum(map(len, g.store().values())), 0)

    def test_leaving_at_any_moment_loses_nothing(self):
        for n in range(0, 40):
            g = Hideout(tabs=[[]], modules={FORGE: 1, GARDEN: 1}, out={FORGE: [("scrap", 50)] * 3, GARDEN: [("food", 3)]}).enter().frame(n)
            (g.reload if n % 2 else lambda: (g.leave(), g.enter()))(); g.run().check(); self.assertEqual(g.total(), {"scrap": 150, "food": 3}, n)

    def test_hidden_crate_is_out_of_reach(self):
        g = self.go(tabs=[[]]); self.assertTrue(all(abs(c["x"] - 500) > 99 for c in g.made))

    def test_crate_on_the_floor_when_the_save_refuses(self):
        g = Hideout(tabs=[[]]); g.file_write = lambda *a: None; g.env = __import__("catspeak").ModEnv(g.api()); g.env.run_file(__import__("hideout").SCRIPT); g.enter().frame(60)
        c = g.made[0]; self.assertEqual(c["depth"], -394.); self.assertEqual((c["visible"], c["x"], c["y"], g.save["general"]["taken"], len(g.made)), (True, 500., 400., {"8": True}, 1)); self.assertEqual(g.total("scrap"), 10)

    def test_waiting_item_survives_a_load_without_its_mod(self):
        g = self.go(tabs=[FULL()], out={FORGE: [("vest", 1), ("scrap", 10)]}); g.off = {"vest"}; g.reload().run(); g.off = set(); g.reload().run()
        self.assertEqual(sorted(r["item"] for r in g.store()["8"]), ["scrap", "vest"])

    # missed days
    def away(self, n, on=True, **k):
        g = Hideout(tabs=[[]], **k)
        if on: g.click()
        g.enter().run(); g.leave(); g.day(n); return g.enter().run().check()

    def test_missed_days(self):
        for n, off, on in ((1, 20, 20), (2, 20, 30), (4, 20, 50), (7, 20, 80), (30, 20, 90)):
            self.assertEqual((self.away(n, False).total("scrap"), self.away(n).total("scrap")), (off, on), n)
        g = self.away(4); self.assertEqual(len(g.notices), 2); g.leave(); g.enter().run(); g.reload().run(); self.assertEqual(g.total("scrap"), 50)

    def test_missed_days_all_modules_and_full_stash(self):
        g = Hideout(tabs=[FULL()], modules=ALL, out={FORGE: [("scrap", 30)], GARDEN: [("food", 7)], AMMO: [("shell", 9)], SCAV: [("vest", 1)]}).click().enter().run()
        g.leave(); g.day(5); g.enter().run().check(); self.assertEqual(g.total(), {"tape": 88, "scrap": 180, "food": 42, "shell": 54, "vest": 6})

    def test_missed_days_leaving_in_between(self):
        for n in range(8, 70, 3):
            g = Hideout(tabs=[[]]).click().enter().run(); g.leave(); g.day(5); g.enter().frame(n); g.reload().run(); self.assertEqual(g.total("scrap"), 60, n)

    def test_switched_off_while_days_are_owed(self):
        g = Hideout(tabs=[[]]).click().enter().run(); g.leave(); g.day(5); g.enter()
        while g.total("scrap") < 30: g.frame()
        g.click().enter().run(); n = g.total("scrap"); self.assertLess(n, 60); g.click().enter().run(); self.assertEqual(g.total("scrap"), 60)

    def test_no_days_before_the_option_or_the_mod(self):
        g = self.away(5, False); g.click().enter().run(); self.assertEqual(g.total("scrap"), 20); g.leave(); g.day(2); g.enter().run(); self.assertEqual(g.total("scrap"), 40)
        g = Hideout(tabs=[[]]).click(); g.day(9); g.enter().run(); self.assertEqual(g.total("scrap"), 10)

    def test_clock_going_back_or_a_guests_clock(self):
        g = Hideout(tabs=[[]]).click().enter().run(); g.leave(); g.day(-5); g.enter().run(); self.assertEqual(g.total("scrap"), 20); g.leave(); g.day(3); g.enter().run(); self.assertEqual(g.total("scrap"), 50)
        g = Hideout(tabs=[[]]).click().enter().run(); g.leave(); g.coop = "guest"; g.day(40); g.enter().run(); self.assertEqual(g.total("scrap"), 20)
        g.leave(); g.coop = None; g.enter().run(); self.assertEqual(g.total("scrap"), 20); g.leave(); g.day(2); g.enter().run(); self.assertEqual(g.total("scrap"), 40)

    def test_hosts_clock_in_the_save_after_a_restart(self):
        for hub in (True, False):       # the guest was in the hideout / only in the raid
            g = Hideout(tabs=[[]]).click().enter().run(); g.leave(); g.coop = "guest"; g.day(40)
            if hub: g.enter().run(); self.assertIsNone(g.file_read(None, "morning")); n = 20; g.leave(); g.coop = None; g.reload().run()
            else: g.fire("draw_gui"); g.coop = None; n = 20; g.enter().run()
            self.assertEqual(g.total("scrap"), n, hub); g.leave(); g.day(3); g.enter().run(); self.assertEqual(g.total("scrap"), n + 30)

    def test_option_button(self):
        g = Hideout(tabs=[[]]).title(); self.assertEqual(g.buttons["missed_days"][0], "Auto Collect: Missed days [OFF]")
        g.click(); self.assertEqual((g.buttons["missed_days"][0], g.messages, g.settings["hideout_auto_collect"]), ("Auto Collect: Missed days [ON]",) * 1 + (["Auto Collect: Missed days [ON]"], {"missed_days": True}))
        g.click(); self.assertFalse(g.settings["hideout_auto_collect"]["missed_days"]); g.lang = "korean"; g.title(); self.assertIn("꺼짐", g.buttons["missed_days"][0])
        g = Hideout(tabs=[[]]); g.ready = False; g.title(); self.assertEqual(g.buttons, {}); g.enter().run(); self.assertEqual(g.total("scrap"), 10)
        g = Hideout(tabs=[[]], missing=("time_local_clock",)).title(); self.assertEqual(g.buttons, {}); g.enter().run(); self.assertEqual(g.total("scrap"), 10)

    def test_crate_without_items_is_left_for_f(self):
        g = Hideout(tabs=[[]]).enter(); g.alarm_works = False; g.run(); self.assertEqual(len(g.made), 1)
        self.assertEqual((g.save["general"]["taken"], [i for i in g.insts if "alarm" in i]), ({}, [])); self.assertIn("left for [F]", g.logs[-1])

    def test_other_mods_changes_to_the_crate_count(self):
        g = Hideout(tabs=[[]]).enter(); g.after_event = lambda rows: rows.append(row("food", 7)); g.run(); self.assertEqual(g.total("food"), 7)

    def test_odd_tabs_are_left_alone(self):
        g = Hideout(tabs=[[row("gone_mod_item", 1, 0)], []]).enter().run()
        self.assertEqual((len(g.tab(0)), len(g.tab(1))), (1, 1))
        g = self.go(tabs=[[row("scrap", 0, 0), row("tape", 1, 1)]]); self.assertEqual(len(g.save["chest"]["chest_0"]["items"]), 2)

    def test_guest_host_solo(self):
        for coop, n in ((None, 10), ("host", 10), ("guest", 10)): self.assertEqual(Hideout(tabs=[[]], coop=coop).enter().run().total("scrap"), n)

    def test_off_without_the_games_functions(self):
        for k in (dict(bridge=False), dict(missing=("db_write",)), dict(missing=("base_output_take",))):
            g = Hideout(tabs=[[]], **k).enter().run(); self.assertEqual((g.made, g.total()), ([], {})); self.assertEqual(sum("off:" in l for l in g.logs), 1)

    def test_languages(self):
        seen = set()
        for l in ("english", "korean", "corean", "chinese_simplified", "chinese_traditional", "german"):
            g = self.go(tabs=[FULL()], lang=l); g.notices.clear(); g.save["chest"]["chest_0"]["items"].pop(); g.frame(700); seen.add(g.notices[0])
        self.assertEqual(len(seen), 4)

    def test_nothing_appears_or_vanishes(self):
        """Random hideouts: every frame keeps the totals, apart from what a crate brings and the log says is lost."""
        class Watched(Hideout):
            def watch(self, before):
                new = self.total(crates=False); came = [l for l in self.logs[self.seen:] if "collected" in l]; lost = [l.split("lost: ")[1] for l in self.logs[self.seen:] if "lost: " in l]
                self.seen = len(self.logs)
                if not came and not lost: assert new == before, (before, new)
                for l in lost: self.gone += int(l.split(" x ")[0])
            seen = gone = 0
        for seed in range(25):
            r = random.Random(seed); items = [i for i in LIMIT]
            def tab():
                out, c = [], 0
                for c in range(0, 88, 1):
                    if r.random() < .93: out.append(row(r.choice(["tape", "scrap", "food"]), 1, c))
                return out
            g = Watched(tabs=[tab() for _ in range(r.randint(1, 3))], modules=ALL, out={m: [(i, r.randint(1, LIMIT[i])) for i in r.choices(items, k=r.randint(0, 9))] for m in (FORGE, GARDEN, AMMO, SCAV)})
            start = sum(g.total().values()); made = sum(n for v in g.out.values() for _, n in v); g.enter()
            days = 4
            for d in range(days): g.run().check(); g.day()
            self.assertEqual(sum(g.total().values()) + g.gone, start + made * days, seed)

    def test_frame_cost(self):
        g = Hideout(tabs=[FULL() for _ in range(14)], modules=ALL, out={SCAV: [("vest", 1)] * 14, FORGE: [("scrap", 9)] * 20}).enter().run(); print("steps in the busiest frame:", g.steps)
        self.assertLess(g.steps, 60000)


if __name__ == "__main__":
    unittest.main()
