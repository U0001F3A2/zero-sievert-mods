"""python -B -m unittest discover -s tests   (no third-party packages)"""
import json
import random
import re
import unittest
from collections import Counter

from tradegame import deep as deep_rows
from tradegame import GEAR, GRID, ROOT, Game, Killed, clean, everything, item, plain, state

BOX = dict(container_amount=3000.0)


def bag():
    return [item("ak", 1, 0, placement="weapon slot 1", mods={"scope": "pso"}, ammo_id="545", ammo_quantity=30.0),
            item("bandage", 3, 0, placement="quick slot 1"), item("vest", 1, 0, placement="armor slot"),
            item("bread", 2, 0), item("map", 1, 9, mod_data={"note": [1, 2]}), item("pouch", 1, 20, container_amount=77.0)]


def tabs():
    return [[item("scrap_box", 1, 0, **BOX), item("scrap_box", 1, 3, container_amount=5.0), item("wires", 9, 10)],
            [item("m4", 1, 0, mods={"scope": "acog", "mag": "m30"}, ammo_id="556", ammo_quantity=12.0, jammed=True,
                  mod_data={"paint": 3}), item("soup", 1, 30, created_from_player=True), item("wires", 4, 40)],
            []]


LANGUAGES = {"english": 0, "german": 0, "korean": 1, "corean": 1, "chinese_simplified": 2, "chinese_traditional": 3}
BAG = ("Bag", "가방", "背包", "背包")
# Every notice, as the player sees it: (English, Korean, Simplified Chinese, Traditional Chinese).
NOTICES = {
    "failed": ("Trade From Stash stopped. Your bag and stash are as last saved.",
               "Trade From Stash가 중단됐습니다. 가방과 보관함은 마지막으로 저장된 상태입니다.",
                "Trade From Stash 已停止。背包和库存保持上次保存时的状态。",
                "Trade From Stash 已停止。背包與儲藏維持上次存檔時的狀態。"),
    "tables": ("Finish the deal or clear both tables first.", "먼저 거래를 끝내거나 양쪽 거래 칸을 비우세요.",
                "请先完成交易，或清空买卖两侧的物品。",
                "請先完成交易，或清空買賣兩側的物品。"),
    "no gear": ("Equip something first: with no gear at all your stash can't be shown here safely.",
                "먼저 장비를 하나 이상 착용하세요. 장비가 없으면 여기서 보관함을 안전하게 열 수 없습니다.",
                "请先装备至少一件物品。没有任何装备时，无法在此安全显示库存。",
                "請先裝備至少一件物品。身上沒有任何裝備時，無法在此安全顯示儲藏。"),
    "collect": ("Collect works with your bag or at the stash, not while a tab is shown here.",
                "보관함 페이지를 보는 동안에는 '수거'를 쓸 수 없습니다. 가방으로 돌아가거나 보관함에서 사용하세요.",
                "显示库存页时无法使用“领取”。请切回背包，或打开库存后使用。",
                "顯示儲藏頁面時無法使用「收取」。請切回背包，或打開儲藏箱後再使用。"),
    "rival": ("Trade From Stash is off: Sell from Stash is enabled too: use only one of the two.",
              "Sell from Stash가 켜져 있어 Trade From Stash가 꺼졌습니다. 둘 중 하나만 사용하세요.",
                "Trade From Stash 已关闭。Sell from Stash 也已启用，请只使用其中一个。",
                "Trade From Stash 已關閉。Sell from Stash 也已啟用，請只使用其中一個。"),
    "no function": ("Trade From Stash is off: the game's function db_write was not found.",
                    "Trade From Stash가 꺼졌습니다. 필요한 게임 기능을 찾지 못했습니다.",
                "Trade From Stash 已关闭。未找到所需的游戏功能。",
                "Trade From Stash 已關閉。找不到所需的遊戲功能。"),
    "no bridge": ("Trade From Stash is off: the game's GML interface was not found.",
                  "Trade From Stash가 꺼졌습니다. 필요한 게임 기능을 찾지 못했습니다.",
                "Trade From Stash 已关闭。未找到所需的游戏功能。",
                "Trade From Stash 已關閉。找不到所需的遊戲功能。"),
}


def situation(name, lang):
    """A game that has just shown the notice."""
    how = {"rival": {"rival": True}, "no function": {"missing": ("db_write",)}, "no bridge": {"bridge": False}}
    stash = [[item("scrap_box", 1, 0, container_amount=0.0, holds="wires")]] if name == "collect" else tabs()
    g = Game(bag()[3:] if name == "no gear" else bag(), stash, lang=lang, **how.get(name, {}))
    g.trade()
    if name == "tables":
        g.move(g.find("bread"), "sell inventory")
    if name not in how:
        g.press(1)
    if name == "collect":
        g.menu(g.find("scrap_box"), "Collect")
    if name == "failed":
        g.fail = {"ui_convert_loot_to_element": g.calls["ui_convert_loot_to_element"] + 2}
        g.press(0)
        g.draw(2)
    return g


class Trade(unittest.TestCase):
    def ok(self, g):
        self.assertEqual(g.errors, [], g.logs)
        self.assertEqual(g.env.globals["tf_off"], "", g.logs)

    def names(self, g, where=GRID):
        return sorted(l["item"] for l in g.on(where))

    def test_looking_at_every_tab_changes_nothing(self):
        for path in ([1], [1, 2, 3], [3, 1, 0], [1, 0, 1, 0], [2, 1, 2, 3, 1]):
            g = Game(bag(), tabs())
            was = g.state()
            for _ in range(2):
                g.trade()
                for n in path:
                    g.press(n)
                g.close()
                self.assertEqual(g.state(), was, path)
                self.assertEqual(plain(g.save["data"]), {})
            self.assertNotIn("trade_from_stash_tab", json.dumps(plain(g.save)))
            self.assertTrue(g.linked())
            self.ok(g)

    def test_korean(self):
        for lang, label in (("english", "Bag"), ("korean", "가방"), ("corean", "가방")):
            g = Game(bag(), tabs())
            g.lang = lang
            g.trade()
            g.draw()
            self.assertIn(label, g.buttons, lang)

    def test_every_notice_in_every_language(self):
        for lang, at in LANGUAGES.items():
            for name, texts in NOTICES.items():
                with self.subTest(lang=lang, notice=name):
                    g = situation(name, lang)
                    self.assertEqual(g.notices, [texts[at]])
                    self.assertTrue(any(line.endswith("| " + texts[0]) for line in g.logs))   # the log stays English
                    self.assertLessEqual(len(texts[at]), 200)
                    if at:
                        rest = texts[at].replace("Trade From Stash", "").replace("Sell from Stash", "")
                        self.assertEqual(re.findall("[A-Za-z]{2,}", rest), [])

    def test_texts_follow_a_switch_of_language(self):
        g = Game(bag(), tabs())
        g.trade()
        g.move(g.find("bread"), "sell inventory")
        for lang, at in list(LANGUAGES.items()) * 2:
            g.lang = lang
            g.fire("language_changed", lang)
            g.draw()
            self.assertEqual(g.buttons, [BAG[at], "1", "2", "3"], lang)
            g.press(1)
            self.assertEqual(g.notices[-1], NOTICES["tables"][at], lang)
        # the off notice is worded when it shows, once per visit to the hideout
        g = Game(bag(), tabs(), rival=True)
        for lang, at in LANGUAGES.items():
            g.lang = lang
            g.fire("enter_hub")
            g.trade()
            self.assertEqual(g.notices[-1], NOTICES["rival"][at], lang)
            g.close()

    def test_a_tab_is_shown_whole_and_in_its_place(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        self.assertEqual(self.names(g), ["scrap_box", "scrap_box", "wires"])
        self.assertEqual([l["container_amount"] for l in g.on(GRID)[:2]], [3000.0, 5.0])
        self.assertEqual([(l["x"], l["y"]) for l in g.on(GRID)], [(0, 0), (48, 0), (32, 16)])
        self.assertEqual(self.names(g, "quick slot 1") + self.names(g, "armor slot"), ["bandage", "vest"])
        g.press(0)
        self.assertEqual(self.names(g), ["bread", "map", "pouch"])
        self.ok(g)

    def test_selling_from_a_tab(self):
        for after in ("close", "bag", "tab", "quit"):
            g = Game(bag(), tabs())
            was = g.state()
            g.trade()
            g.press(2)
            g.deal(sell=[g.find("m4")])
            if after == "bag":
                g.press(0)
            if after == "tab":
                g.press(1)
            if after == "quit":
                g = g.reload()
            else:
                g.close()
            now = g.state()
            self.assertEqual({k: v for k, v in now.items() if k != "chest_1"}, {k: v for k, v in was.items() if k != "chest_1"}, after)
            self.assertEqual(Counter(was["chest_1"]) - Counter(now["chest_1"]), Counter([clean(tabs()[1][0])]), after)
            self.ok(g)

    def test_selling_a_part_of_a_stack_and_from_a_box(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        g.find("wires")["quantity"] = 5.0
        part = item("wires", 4, 0)
        g.put(part, GRID)
        g.find("scrap_box")["container_amount"] = 2750.0
        g.deal(sell=[part])
        g.close()
        tab = {(r["item"], r["quantity"], r.get("container_amount")) for r in g.save["chest_0"]}
        self.assertEqual(tab, {("wires", 5.0, None), ("scrap_box", 1.0, 2750.0), ("scrap_box", 1.0, 5.0)})
        self.ok(g)

    def test_buying_into_a_tab_and_into_the_bag(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(3)
        g.deal(buy=[item("medkit", 2, 5)])
        g.press(0)
        g.deal(buy=[item("beer", 1, 6)])
        g.close()
        self.assertEqual([r["item"] for r in g.save["chest_2"]], ["medkit"])
        self.assertEqual(g.save["chest_2"][0]["placement"], "other inventory")
        self.assertIn("beer", [r["item"] for r in g.save["bag"]])
        self.ok(g)

    def test_a_stray_put_into_the_next_tab_is_shown_there(self):
        g = Game(bag(), [[item("i%d" % i, 1, i) for i in range(88)], [item("x", 1, 0)]])
        g.trade()
        g.press(1)
        g.deal(sell=[g.find("i3")])
        self.assertTrue(g.stash_try_store(item("dlc", 1, 0)))
        g.deal(buy=[item("new", 1, 0)])                           # no room left in this tab for the stray
        g.press(2)
        self.assertEqual(sorted(self.names(g)), ["dlc", "x"])
        g.close()
        self.assertEqual(sorted(r["item"] for r in g.save["chest_1"]), ["dlc", "x"])
        self.assertEqual(len(g.save["chest_0"]), 88)
        self.ok(g)

    def test_a_refused_item_keeps_its_place_in_the_tab(self):
        g = Game(bag(), [[item("wires", 5, 0), item("soup", 1, 5), item("m4", 1, 9)]])
        was = [(r["item"], r["x"], r["y"]) for r in g.save["chest_0"]]
        g.trade()
        g.press(1)
        g.deal(sell=[g.find("soup"), g.find("m4")], buy=[item("tank", 1, 0)], space=False)
        g.draw()
        a = g.reload()
        self.assertEqual(sorted((r["item"], r["x"], r["y"]) for r in a.save["chest_0"]), sorted(was))

    def test_a_trial_copy_left_in_the_bag_goes_at_the_next_load(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.save["bag"].append(item("soup", 1, 40, placement=GRID, trade_from_stash_tab=-1.0))
        a = g.reload(json.dumps(plain(g.save)))
        self.assertEqual(a.state(), was)
        self.ok(a)

    def test_a_refused_deal_leaves_the_bag_right(self):
        for end in ("quit", "close", "clear"):
            g = Game(bag(), tabs())
            was = g.state()
            g.trade()
            g.press(1)
            wires = g.find("wires")
            g.deal(sell=[wires], buy=[item("tank", 1, 0)], space=False)
            g.draw()
            self.assertEqual(state(json.loads(g.disk[-1])), was)
            if end == "quit":
                g = g.reload()
            else:
                if end == "clear":
                    g.move(wires, GRID)
                    g.ui = [e for e in g.ui if e[0] != "buy inventory"]
                    g.press(0)
                g.close()
            self.assertEqual(g.state(), was, end)
            self.ok(g)

    def test_closing_with_goods_on_the_sell_table(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.trade()
        g.press(1)
        g.move(g.find("wires"), "sell inventory")
        g.close()
        self.assertEqual(g.state(), was)
        self.ok(g)

    def test_a_tab_is_left_only_with_empty_tables(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.trade()
        bread = g.find("bread")
        g.move(bread, "sell inventory")
        g.press(1)
        self.assertIsNone(g.env.globals["tf_page"])
        self.assertIn("clear both tables", g.notices[-1])
        g.move(bread, GRID)
        g.press(1)
        g.put(item("tank", 1), "buy inventory")
        for n in (0, 2):
            g.press(n)
            self.assertEqual(g.env.globals["tf_page"], 0)
        g.close()
        self.assertEqual(g.state(), was)
        self.ok(g)

    def test_nothing_moves_while_an_item_is_dragged(self):
        g = Game(bag(), tabs())
        g.trade()
        g.drag = {"loot": g.find("bread"), "from": GRID}
        g.press(1)
        self.assertIsNone(g.env.globals["tf_page"])
        self.ok(g)

    def test_gear_put_on_from_a_tab_and_taken_off_into_it(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(2)
        g.move(g.find("m4"), "weapon slot 2")
        g.move(g.find("vest", "armor slot"), GRID)
        g.press(1)
        g.close()
        self.assertEqual({r["placement"]: r["item"] for r in g.save["bag"] if r["placement"] in GEAR},
                         {"weapon slot 1": "ak", "quick slot 1": "bandage", "weapon slot 2": "m4"})
        self.assertIn("vest", [r["item"] for r in g.save["chest_1"]])
        self.assertNotIn("trade_from_stash_tab", json.dumps(plain(g.save["chest_1"])))
        self.ok(g)

    # -- found in review ---------------------------------------------------------------------------
    def full_tab(self):
        return [item("i%d" % i, 1, i) for i in range(87)]

    def test_collect_would_count_the_shown_tab_twice(self):
        box = item("scrap_box", 1, 0, container_amount=0.0, holds="wires")
        g = Game(bag(), [[box, item("wires", 9, 1)], [item("wires", 2, 0)]])
        g.trade()
        self.assertEqual(g.actions, set())
        g.press(1)
        g.menu(g.find("scrap_box"), "Collect")
        self.assertIn("Collect works", g.notices[-1])
        g.press(0)
        self.assertEqual(g.actions, set())
        g.press(1)
        g.close()
        self.assertEqual(g.actions, set())
        self.assertEqual([(r["quantity"], r.get("container_amount")) for r in g.save["chest_0"]], [(1, 0), (9, None)])
        self.ok(g)

    def test_the_game_stores_what_finds_no_room_at_the_close(self):
        for tabs_ in ([self.full_tab(), [item("x", 1, 0)]], [[item("x", 1, 0)], self.full_tab()],
                      [self.full_tab(), [item("y%d" % i, 1, i) for i in range(88)]]):
            page = 0 if len(tabs_[0]) == 87 else 1
            g = Game(bag(), tabs_ if page else tabs_)
            stack = g.save["chest_%d" % page][5]
            stack["quantity"] = 5.0
            was = Counter()
            for k, n in ((json.loads(k)["item"], n * json.loads(k)["quantity"]) for k, n in everything(plain(g.save)).items()):
                was[k] += n
            g.trade()
            g.press(page + 1)
            g.move(g.find("i7"), "sell inventory")
            five = g.find("i5")
            g.split(five, 1)
            g.split(five, 1)
            self.assertIsNone(g.room(g.on(GRID)))
            g.close()
            now = Counter()
            for k, n in ((json.loads(k)["item"], n * json.loads(k)["quantity"]) for k, n in everything(plain(g.save)).items()):
                now[k] += n
            self.assertEqual(now, was)
            self.assertNotIn("trade_from_stash", json.dumps(plain(g.save)))
            if len(tabs_[1]) < 88:                                 # and it has a place of its own
                for k in ("chest_0", "chest_1"):
                    cells = [(r["x"], r["y"]) for r in g.save[k]]
                    self.assertEqual(len(cells), len(set(cells)), k)
            self.ok(g)

    def test_no_change_while_a_question_is_open(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(2)
        g.popup = True
        for n in (0, 1):
            g.press(n)
            self.assertEqual(g.env.globals["tf_page"], 1)
        g.popup = False
        g.menu(g.find("m4"), "Scrap")
        g.draw()
        g.close()
        self.assertEqual(sorted(r["item"] for r in g.save["chest_1"]), ["scrap", "soup", "wires"])
        self.ok(g)

    def test_an_item_used_from_a_tab_is_gone_after_a_kill(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(2)
        g.menu(g.find("soup"), "Use")
        g.draw()
        for save in (g.disk[-1],):
            again = g.reload(save)
            self.assertEqual(sorted(r["item"] for r in again.save["chest_1"]), ["m4", "wires"])
            self.assertEqual(again.state()["bag"], state({"bag": bag()})["bag"])
        g.close()
        self.ok(g)

    def test_used_up_items_dont_stop_it(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        g.env.globals["tf_bag"][0]["quantity"] = 0.0
        g.press(0)
        self.assertEqual(self.names(g), ["map", "pouch"])
        g.close()
        self.ok(g)

    def test_a_failure_closes_the_screen(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.trade()
        g.press(1)
        g.fail = {"ui_convert_loot_to_element": g.calls["ui_convert_loot_to_element"] + 2}
        g.press(0)
        g.draw(2)
        self.assertFalse(g.open)
        self.assertEqual(g.state(), was)
        self.assertNotEqual(g.env.globals["tf_off"], "")

    def test_a_save_that_fails_after_a_deal_is_done_again(self):
        for name in ("db_write", "db_open", "SnapDeepCopy", "db_read_ext"):
            for off in range(1, 9):
                g = Game(bag(), tabs())
                g.trade()
                g.press(2)
                m4 = g.find("m4")
                g.move(m4, "sell inventory")
                g.draw()
                # the game's own calls inside the deal come first: fail only inside the mod's event
                fire = g.fire

                def in_event(event, *a):
                    if event == "trade_completed":
                        g.fail = {name: g.calls[name] + off}
                    fire(event, *a)
                    if event == "trade_completed":
                        g.db = g.db if g.env.globals["tf_db"] else None
                g.fire = in_event
                g.deal(buy=[item("medkit", 1, 0)])
                g.fire = fire
                g.fail = {}
                g.draw(3)
                g.press(0)
                g.close()
                with self.subTest(name=name, off=off):
                    self.assertEqual(sorted(r["item"] for r in g.save["chest_1"]), ["medkit", "soup", "wires"], g.logs)
                    self.assertEqual(g.state()["bag"], state({"bag": bag()})["bag"])

    def test_buying_into_an_empty_tab_killed_at_every_save(self):
        def visit(g):
            g.trade()
            g.press(3)
            g.deal(buy=[item("bread", 2, 0)])
            g.press(0)
            g.close()
        for own in (bag(), bag()[1:2] + bag()[3:], bag()[:1] + bag()[3:]):    # one quick slot, one gun
            g = Game(own, tabs())
            visit(g)
            for n in range(1, len(g.disk) + 1):
                k = Game(own, tabs())
                k.kill_at = n
                with self.assertRaises(Killed):
                    visit(k)
                a = k.reload()
                everywhere = Counter(r["item"] for key in a.save if key != "data" for r in a.save[key])
                with self.subTest(save=n, gear=len(own)):
                    self.assertEqual(Counter(r["item"] for r in own) - everywhere, Counter())
                    self.assertLessEqual(everywhere["bread"], 2)
                    self.assertEqual((everywhere["map"], everywhere["pouch"], everywhere["m4"]), (1, 1, 1))

    def test_without_any_gear_no_tab_is_shown(self):
        g = Game(bag()[3:], tabs())
        was = g.state()
        g.trade()
        g.press(1)
        self.assertIsNone(g.env.globals["tf_page"])
        self.assertIn("Equip something first", g.notices[-1])
        g.deal(sell=[g.find("bread")])
        g.close()
        self.assertEqual(g.state()["chest_0"], was["chest_0"])
        self.assertEqual(len(g.save["bag"]), 2)
        self.ok(g)

    def test_an_old_record_does_not_double_the_bag(self):
        # killed with a tab shown; without this mod, map and pouch went to tab 3 and beer was picked up
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        s = json.loads(g.disk[-1])
        moved = [r for r in s["bag"] if r["item"] in ("map", "pouch")]
        s["bag"] = [r for r in s["bag"] if r not in moved] + [plain(item("beer", 1, 30))]
        s["chest_2"] = moved
        was = state(s)
        g = g.reload(json.dumps(s))
        self.assertEqual(g.state(), was)
        self.assertEqual(plain(g.save["data"]), {})

    def test_a_raid_that_begins_with_a_tab_shown(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.trade()
        g.press(1)
        g.ui_inventory_close_all()
        g.save["raid"] = deep_rows(g.save["bag"])                # go_to_map copies the bag in the same step
        g.target, g.hub = "raid", False
        g.draw(2)
        self.assertEqual(g.state(), was)
        self.assertEqual(state({"bag": plain(g.save["raid"])})["bag"], was["bag"])
        self.assertEqual(state({"bag": plain(g.save["raid"])})["gear"], was["gear"])
        self.ok(g)

    def test_the_mods_are_reloaded_with_a_tab_shown(self):
        g = Game(bag(), tabs())
        was = g.state()
        g.trade()
        g.press(2)
        g.fire("mod_unload")
        self.assertFalse(g.open)
        self.assertEqual((g.state(), plain(g.save["data"])), (was, {}))
        self.ok(g)

    def test_another_save_is_loaded_with_a_tab_shown(self):
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        g.open = g.trading = False                                # quit to the menu: nothing is saved
        g.ui, g.player = [], False
        g.draw(3)
        other = Game([item("knife", 1, 0)], [[item("rock", 1, 0)], [], []])
        g.save, g.player = other.save, True
        for order in ("draw", "enter_hub"):
            if order == "draw":
                g.draw()
            g.fire("enter_hub")
            g.draw(3)
        self.assertEqual([r["item"] for r in g.save["bag"]], ["knife"])
        self.assertEqual([r["item"] for r in g.save["chest_0"]], ["rock"])

    def test_the_gear_in_use_is_the_saved_one(self):
        for path in ([0], [1], [1, 2], [1, 0]):
            g = Game(bag(), tabs())
            g.trade()
            for n in path:
                g.press(n)
            g.close()
            self.assertTrue(g.linked(), path)
            g.loadout["armor slot"]["durability"] = 55.0          # wear or a repair afterwards
            self.assertIn(55.0, [r["durability"] for r in g.save["bag"]])
            self.ok(g)
        g = Game(bag(), tabs())                                   # and after a load that puts things right
        g.trade()
        g.press(1)
        g.inventory_write_to_db()
        a = g.reload(json.dumps(plain(g.save)))
        self.assertIn("put right", " ".join(a.logs))
        self.assertTrue(a.linked())
        g.ui_inventory_close_all()
        g.save["raid"] = deep_rows(g.save["bag"])
        g.target, g.hub = "raid", False
        g.draw(2)
        self.assertTrue(g.linked())

    def test_a_stack_taken_out_of_a_box_is_saved_with_it(self):
        g = Game(bag(), [[item("nail_box", 1, 0, container_amount=35.0, holds="nail")]])
        g.trade()
        g.press(1)
        g.menu(g.find("nail_box"), "Use")
        g.draw()
        a = g.reload()
        self.assertEqual(sorted((r["item"], r["quantity"], r.get("container_amount")) for r in a.save["chest_0"]),
                         [("nail", 10.0, None), ("nail_box", 1.0, 25.0)])
        self.ok(g)

    def test_an_empty_bag_and_an_empty_first_tab(self):
        g = Game(bag()[:3], [[], tabs()[1]])
        was = g.state()
        g.trade()
        for n in (1, 2, 1, 2, 0):
            g.press(n)
        self.assertTrue(g.open)
        g.press(2)
        g.close()
        self.assertEqual(g.state(), was)
        self.ok(g)

    def test_a_failure_then_a_kill_keeps_the_tab(self):
        def visit(g):
            g.trade()
            g.press(1)
            g.fail = {"ui_convert_loot_to_element": g.calls["ui_convert_loot_to_element"] + 2}
            g.press(2)
            g.draw(3)
        g = Game(bag(), tabs())
        was = g.state()
        visit(g)
        for n in range(1, len(g.disk) + 1):
            k = Game(bag(), tabs())
            k.kill_at = n
            with self.assertRaises(Killed):
                visit(k)
            with self.subTest(save=n):
                self.assertEqual(k.reload().state(), was)

    def test_what_the_game_puts_into_the_tab_meanwhile_stays(self):
        for end in ("close", "bag", "switch"):
            g = Game(bag(), [[item("i%d" % i, 1, i) for i in range(88)], [item("x", 1, 0)]])
            g.trade()
            g.press(1)
            g.deal(sell=[g.find("i3")])
            self.assertTrue(g.stash_try_store(item("dlc", 1, 0)))
            g.deal(sell=[g.find("i4")])
            if end == "bag":
                g.press(0)
            if end == "switch":
                g.press(2)
                g.press(1)
                self.assertIn("dlc", self.names(g))
            g.close()
            self.assertEqual(sorted(r["item"] for r in g.save["chest_0"]),
                             sorted(["i%d" % i for i in range(88) if i not in (3, 4)] + ["dlc"]), end)
            cells = [(r["x"], r["y"]) for r in g.save["chest_0"]]
            self.assertEqual(len(cells), len(set(cells)), end)
            self.ok(g)

    # -- the game is killed at any moment --------------------------------------------------------
    def walk(self, g):
        """A visit with everything in it. Yields after each step what the player should own at least and most."""
        g.trade()
        g.press(1)
        g.deal(sell=[g.find("wires")], buy=[item("tank", 1, 0)], space=False)
        g.draw()
        g.move(g.find("wires", "sell inventory"), GRID)
        g.ui = [e for e in g.ui if e[0] != "buy inventory"]
        g.deal(sell=[g.find("wires")])
        g.press(2)
        g.deal(sell=[g.find("soup")], buy=[item("medkit", 1, 50)])
        g.press(3)
        g.press(0)
        g.deal(sell=[g.find("bread")])
        g.press(2)
        g.close()

    def test_killed_at_every_save(self):
        g = Game(bag(), tabs())
        start = everything(plain(g.save))
        self.walk(g)
        self.ok(g)
        end = everything(plain(g.save))
        saves = len(g.disk)
        self.assertGreater(saves, 25)
        must = start & end                                       # never sold: always there
        may = start | end                                        # sold or bought on the way: at most this
        for n in range(1, saves + 1):
            g = Game(bag(), tabs())
            g.kill_at = n
            with self.assertRaises(Killed):
                self.walk(g)
            again = g.reload()
            now = everything(plain(again.save))
            with self.subTest(save=n):
                self.assertEqual(must - now, Counter(), "lost")
                self.assertEqual(now - may, Counter(), "doubled")
                own = again.state()
                self.assertEqual(own["gear"], state({"bag": bag()})["gear"])
                self.assertEqual([x for x in own["bag"] if "scrap_box" in x or "m4" in x], [], "a tab in the bag")
                self.assertEqual(plain(again.save["data"]), {})
                self.assertNotIn("trade_from_stash_tab", json.dumps(plain(again.save)))
                self.ok(again)

    def test_a_deal_is_whole_or_repaired_at_every_save_after_it(self):
        def visit(g):
            g.trade()
            g.press(2)
            g.deal(sell=[g.find("soup")], buy=[item("medkit", 1, 0)])
        g = Game(bag(), tabs())
        g.trade()
        g.press(2)
        before = len(g.disk)
        g.deal(sell=[g.find("soup")], buy=[item("medkit", 1, 0)])
        for n in range(before + 2, len(g.disk) + 1):              # the first is the game's own, before the deal
            k = Game(bag(), tabs())
            k.kill_at = n
            with self.assertRaises(Killed):
                visit(k)
            a = k.reload()
            with self.subTest(save=n):
                self.assertEqual(sorted(r["item"] for r in a.save["chest_1"]), ["m4", "medkit", "wires"])
                self.assertEqual(a.state()["bag"], state({"bag": bag()})["bag"])

    def test_an_old_record_does_no_harm(self):
        # killed while a tab was shown, then played on without this mod
        g = Game(bag(), tabs())
        g.trade()
        g.press(1)
        s = json.loads(g.disk[-1])
        s["bag"] = [plain(item("other", 1, 0))]
        g = g.reload(json.dumps(s))
        # it can't be told from a tab with only new goods: nothing may be lost, whatever it takes it for
        self.assertIn("other", [r["item"] for r in list(g.save["bag"]) + list(g.save["chest_0"])])
        self.assertEqual(sum(r["item"] in ("scrap_box", "wires") for r in g.save["chest_0"]), 3)
        self.assertEqual(plain(g.save["data"]), {})

    # -- when something doesn't work ---------------------------------------------------------------
    def test_every_way_to_the_item_class(self):
        for classes, tries in ((("asset",), 0), (("script",), 1), (("global",), 2), (("global", "silent"), 0)):
            g = Game(bag(), tabs(), classes=classes)
            was = g.state()
            g.trade()
            for _ in range(tries + 1):
                g.press(1)
            self.assertEqual(self.names(g), ["scrap_box", "scrap_box", "wires"], g.logs)
            g.close()
            self.assertEqual(g.state(), was)
            self.assertEqual(g.env.globals["tf_off"], "")

    def test_no_way_to_show_an_item_leaves_the_game_alone(self):
        for classes in ((), ("silent",)):
            self.no_way(classes)

    def no_way(self, classes):
        g = Game(bag(), tabs(), classes=classes)
        was = g.state()
        g.trade()
        for _ in range(4):
            g.press(1)
        self.assertEqual(self.names(g), ["bread", "map", "pouch"])
        self.assertIn("did not let the mod show an item", g.env.globals["tf_off"])
        g.deal(sell=[g.find("bread")])
        g.close()
        now = g.state()
        self.assertEqual(now["chest_0"], was["chest_0"])
        self.assertEqual(len(now["bag"]), 2)

    def test_a_game_function_that_throws_at_any_call_loses_nothing(self):
        for name in ("ui_convert_loot_to_element", "LootTake", "db_write", "db_open", "db_close", "SnapDeepCopy",
                     "inventory_write_to_db", "uiFind", "db_read_ext"):
            for n in range(1, 60):
                g = Game(bag(), tabs())
                was = everything(plain(g.save))
                g.fail = {name: n}
                g.trade()
                for k in (1, 2, 0, 3):
                    g.press(k)
                g.db = None                                       # the game's own next db_open starts anew
                hit = g.calls[name] >= n
                g.close()
                g.db = None
                g.draw(3)
                again = g.reload(json.dumps(plain(g.save)))
                now = everything(plain(again.save))
                with self.subTest(name=name, call=n):
                    self.assertEqual(was - now, Counter(), g.logs)
                    self.assertEqual(now - was, Counter(), g.logs)
                if not hit:
                    break

    def test_missing_functions_and_a_rival_switch_it_off(self):
        for kw in ({"missing": ("db_write",)}, {"missing": ("ui_convert_loot_to_element",)}, {"bridge": False}, {"rival": True}):
            g = Game(bag(), tabs(), **kw)
            was = g.state()
            g.trade()
            g.press(1)
            self.assertEqual(g.buttons, [])
            self.assertEqual(sum("is off" in n for n in g.notices), 1, kw)
            g.close()
            self.assertEqual(g.state(), was)
            self.assertEqual(g.errors, [])

    def test_the_buttons_show_only_on_a_trade_screen_in_the_hideout(self):
        g = Game(bag(), tabs())
        g.draw()
        self.assertEqual(g.buttons, [])
        g.trade()
        self.assertEqual(g.buttons, ["Bag", "1", "2", "3"])
        g.trading, g.stash_open = False, True
        g.draw()
        self.assertEqual(g.buttons, [])
        g.trading, g.stash_open, g.hub = True, False, False
        g.draw()
        self.assertEqual(g.buttons, [])

    def test_it_never_uses_the_calls_that_rebuild_items(self):
        code = "\n".join(line.split("--")[0] for line in (ROOT / "mod" / "init.script").read_text(encoding="utf8").splitlines())
        for call in ("InventoryAdd(", "StashSetPage(", "InventoryRemove("):
            self.assertNotIn(call, code)

    def test_random_visits(self):
        rng = random.Random(20261224)
        for trial in range(200):
            pages = [[item(rng.choice(["box", "gun", "wires", "nail"]), rng.randint(1, 9), s, uid=(t, s),
                           **({"container_amount": float(rng.choice((0, 5, 250, 3000)))} if rng.random() < .3 else {}))
                      for s in rng.sample(range(88), rng.choice((0, 1, 5, 40, 88)))] for t in range(rng.randint(1, 5))]
            g = Game([item("own", 1, s, uid=("bag", s)) for s in rng.sample(range(88), rng.randint(0, 20))] + bag()[:3], pages)
            want, uid = everything(plain(g.save)), 0
            for _ in range(2):
                g.trade()
                for _ in range(rng.randint(0, 8)):
                    act = rng.random()
                    grid = g.on(GRID)
                    if act < .5:
                        g.press(rng.randint(0, len(pages)))
                    elif act < .75 and grid:
                        loot = rng.choice(grid)
                        want[clean(plain(loot))] -= 1
                        g.deal(sell=[loot])
                    elif act < .85 and len(grid) < 88:
                        uid += 1
                        new = item("new", 1, 0, uid=("new", trial, uid))
                        want[clean(plain(new))] += 1
                        g.deal(buy=[new])
                    elif grid:
                        loot = rng.choice(grid)
                        g.deal(sell=[loot], space=False)
                        g.draw()
                        self.assertTrue(g.seat(loot))
                        g.move(loot, GRID)
                if rng.random() < .4:
                    g = g.reload(json.dumps(plain(g.save)))
                else:
                    g.close()
                with self.subTest(trial=trial):
                    self.assertEqual(everything(plain(g.save)), +want)
                    self.ok(g)


if __name__ == "__main__":
    unittest.main()
