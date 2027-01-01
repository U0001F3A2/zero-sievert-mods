import configparser
from copy import deepcopy
import random
import re
import unittest

from game import ROOT, Game, loot, bag, cell, layout, quantity


def full(free=1, item="a"):
    return [loot(item, 10 - free)] + [loot("b", 10, i) for i in range(1, 88)]


# Every notice, as the player sees it: (English, Korean, Simplified Chinese, Traditional Chinese).
NOTICES = {
    "stored": ("Quick Stack stored 3 items from 1 stack.", "가방의 스택 1개에서 물품 3개를 보관했습니다.",
                "已将背包中的 1 组物品（共 3 件）存入库存。",
                "已將背包中的 1 個堆疊（共 3 件物品）存入儲藏箱。"),
    "skipped": ("Quick Stack stored 1 item from 1 stack. Skipped protected tabs (1).",
                "가방의 스택 1개에서 물품 1개를 보관했습니다. 보호된 페이지(1)는 건너뛰었습니다.",
                "已将背包中的 1 组物品（共 1 件）存入库存。已跳过受保护的库存页（1）。",
                "已將背包中的 1 個堆疊（共 1 件物品）存入儲藏箱。已跳過受保護的儲藏頁面（1）。"),
    "nothing": ("Quick Stack stored nothing: nothing to store, or no room.",
                "보관할 물품이 없거나 공간이 부족합니다.",
                "没有可存放的物品，或空间不足。",
                "沒有可存放的物品，或空間不足。"),
    "interrupted": ("Quick Stack stopped after 1 item. Press F10 again to continue.",
                    "물품 1개를 보관한 뒤 중단됐습니다. 계속하려면 F10을 다시 누르세요.",
                "存放 1 件物品后已停止。再按一次 F10 可继续。",
                "存放 1 件物品後已停止。再按一次 F10 可繼續。"),
    "failed": ("Quick Stack stopped after 0 items. Last transfer cancelled.",
               "물품 0개를 보관한 뒤 중단됐습니다. 마지막 이동은 취소됐습니다.",
                "存放 0 件物品后已停止。最后一次转移已取消。",
                "存放 0 件物品後已停止。最後一次移動已取消。"),
    "check": ("Quick Stack stopped. Check your bag and stash before continuing.",
              "Quick Stack이 중단됐습니다. 계속하기 전에 가방과 보관함을 확인하세요.",
                "Quick Stack 已停止。请先检查背包和库存，再继续操作。",
                "Quick Stack 已停止。請先檢查背包和儲藏箱，再繼續操作。"),
    "pending": ("Quick Stack has items to return. Make room in your bag and press F10.",
                "돌려받을 물품이 있습니다. 가방에 공간을 만든 뒤 F10을 누르세요.",
                "有物品待归还。请在背包中腾出空间，然后按 F10。",
                "有物品待歸還。請先在背包騰出空間，再按 F10。"),
    "returned": ("Quick Stack returned the remaining items.", "남은 물품을 가방에 돌려놓았습니다.",
                "剩余物品已放回背包。",
                "剩餘物品已放回背包。"),
    "open": ("Close your inventory, then press F10.", "소지품 화면을 닫은 뒤 F10을 누르세요.",
                "请先关闭物品栏，再按 F10。",
                "請先關閉背包，再按 F10。"),
    "closing": ("Inventory is closing. Press F10 again.", "소지품 화면이 닫히는 중입니다. F10을 다시 누르세요.",
                "物品栏正在关闭，请再按一次 F10。",
                "背包正在關閉，請再按一次 F10。"),
}
KEEP = ("Keep in bag on/off", "가방에 남기기 켜기/끄기", "保留在背包：开/关", "保留在背包：開/關")
LANGUAGES = {"english": 0, "german": 0, "korean": 1, "corean": 1, "chinese_simplified": 2,
             "chinese_traditional": 3}


def situation(name, lang):
    """A game that has just shown the notice."""
    if name == "nothing":
        g = Game([], [[]], lang=lang)
    elif name == "skipped":
        g = Game([bag("a", 1)], [[loot("a", 2), loot("gun", 1, 1)], [loot("a", 2)]], lang=lang)
    elif name == "interrupted":
        g = Game([bag("a", 1), bag("b", 1, 1)], [[loot("a", 1), loot("b", 1, 1)]], lang=lang)
        g.draw(True, True)
        while not g.writes:
            g.draw()
        g.open = True
        g.draw()
        return g
    elif name in ("pending", "returned"):
        g = Game([bag("a", 8)], [full(2)], lang=lang)
        g.reject_adds = True
        g.press()
        g.reject_adds = name == "pending"
    else:
        g = Game([bag("a", 3)], [[loot("a", 1)]], lang=lang)
        if name in ("failed", "check"):
            g.reject_removes.add(1)
        if name == "check":
            g.reject_writes.add(2)
        if name in ("open", "closing"):
            g.open = True
            g.draw()
            g.open = name == "open"
            g.draw(True, True)
            return g
    g.press()
    return g


class QuickStack(unittest.TestCase):
    def press(self, game):
        old = game.totals()
        steps = game.press()
        self.assertEqual(old, game.totals())
        for tab in game.pages:
            layout(tab, game.sizes)
        return steps

    def test_top_up_everywhere_before_adding_one_stack(self):
        g = Game([bag("a", 9), bag("new", 4, 1)], [[loot("a", 8)], [], [loot("a", 6)]])
        g.quest = {"new"}
        self.press(g)
        self.assertEqual(g.pages, [[loot("a", 10), loot("a", 3, 1)], [], [loot("a", 10)]])
        self.assertEqual(g.bag, [bag("new", 4, 1)])
        self.assertEqual(g.writes, [0, 2])
        self.press(g)
        self.assertEqual(g.writes, [0, 2])

    def test_overflow_skips_full_tab_and_empty_tab(self):
        g = Game([bag("a", 5)], [full(), [], [loot("a", 10)]])
        self.press(g)
        self.assertEqual(g.bag, [])
        self.assertEqual(g.pages[0], full(0))
        self.assertEqual(g.pages[1:], [[], [loot("a", 10), loot("a", 4, 1)]])

    def test_partial_deposit_into_full_tab(self):
        g = Game([bag("a", 6)], [full(2), full(0, "c"), full(1)])
        self.press(g)
        self.assertEqual(g.pages, [full(0), full(0, "c"), full(0)])
        self.assertEqual(g.bag, [bag("a", 3)])
        self.assertEqual(len(g.removes), 1)
        self.assertEqual(g.data, {})

    def test_fully_blocked_no_write(self):
        g = Game([bag("a", 6)], [full(0), full(0, "c")])
        self.press(g)
        self.assertEqual((g.writes, g.removes, g.adds), ([], [], []))
        self.assertIn("no room", g.notices[-1])

    def test_multiple_sources_one_destination_live_limit(self):
        g = Game([bag("a", 18), bag("a", 7, 1)], [[loot("a", 12)]])
        g.limits["a"] = 20
        self.press(g)
        self.assertEqual(g.pages, [[loot("a", 20), loot("a", 17, 1)]])
        self.assertEqual(g.bag, [])

    def test_rotation_required(self):
        rows = [loot("a", 10, 0)] + [loot("b", 10, i) for i in range(2, 88) if i not in (7, 15)]
        g = Game([bag("a", 4)], [rows])
        g.sizes["a"] = (2, 1)
        self.press(g)
        self.assertEqual(g.pages[0], rows + [loot("a", 4, 7, rotation=90)])

    def test_existing_rotation_and_grid_holes(self):
        rows = [loot("a", 10, 1, rotation=90), loot("b", 1, 0), loot("b", 1, 8)]
        g = Game([bag("a", 2)], [rows])
        g.sizes["a"] = (2, 1)
        self.press(g)
        self.assertEqual(g.pages[0], rows + [loot("a", 2, 2)])

    def test_durability_and_location(self):
        g = Game([bag("a", 8, durability=75)], [[loot("a", 8)], [loot("a", 7, durability=75)]])
        self.press(g)
        self.assertEqual(g.writes, [1])
        self.assertEqual(g.pages[1], [loot("a", 10, durability=75), loot("a", 5, 1, durability=75)])

    def test_protect_equipment_quick_slots_quests_and_gun_ammo(self):
        ids = ["primaryammo", "secondammo", "quest", "active", "craft", "ammo", "bandage"]
        g = Game([bag(k, 2, i) for i, k in enumerate(ids)] +
                 [loot("bandage", 2, 6, placement="quick slot 1")],
                 [[loot(k, 1, i) for i, k in enumerate(ids)]])
        g.guns = {"primary": {"ammo_id": ids[0]}, "secondary": {"ammo_id": ids[1]}}
        g.quest = {"quest"}
        g.needs = {"active": [{"kind": "craft"}, {"kind": "quest"}], "craft": [{"kind": "craft"}]}
        self.press(g)
        self.assertEqual([m["item"] for m in g.removes], ["craft", "ammo", "bandage"])
        self.assertEqual(g.bag[-1]["placement"], "quick slot 1")
        self.assertEqual([m["item"] for m in g.bag[:-1]], ids[:4])

    def test_protect_foreign_data_containers_and_singletons(self):
        g = Game([bag("a", 3, mod_data={"roll": 1}), bag("a", 1, 1, strange=3),
                  bag("case", 1, 2), bag("gun", 1, 3), bag("a", 11, 4)],
                 [[loot("a", 3), loot("case", 1, 1), loot("vest", 1, 2)]])
        g.limits["case"] = 5
        self.press(g)
        self.assertEqual((g.reads, g.writes, g.removes), (0, [], []))

    def test_skip_whole_unsafe_page_even_for_unrelated_row(self):
        bad = [loot("b", 11, 1), loot("b", 1, 1, durability=101),
               loot("b", 1, 1, mod_data={"keep": True}), loot("b", 1, 1, surprise=42),
               loot("gun", 1, 1),
               loot("b", 1, 1, rotation=45), loot("b", 1, 0), loot("b", 1, 88),
               loot("missing", 1, 1), loot("b", 3.5, 1), loot("b", 2, 1, x=1)]
        for row in bad:
            with self.subTest(row=row):
                g = Game([bag("a", 1)], [[loot("a", 2), row], [loot("a", 2)]])
                g.unknown.add("missing")
                g.press()
                self.assertEqual(g.writes, [1])
                self.assertIn("protected tabs (1)", g.notices[-1])
                self.assertEqual(g.pages[0], [loot("a", 2), row])

    def test_without_the_games_functions_containers_are_left_alone(self):
        for kw in ({"bridge": False}, {"missing": ("db_read_ext",)}, {"missing": ("db_force_save_soft",)},
                   {"missing": ("item_container_get_item_id",)}):
            with self.subTest(**kw):
                box = loot("case", 1, container_amount=25)
                g = Game([bag("a", 2)], [[deepcopy(box)], [loot("a", 9)], [loot("a", 1), loot("case", 1, 1, container_amount=30)]], **kw)
                self.press(g)
                self.assertEqual(g.pages[:2], [[box], [loot("a", 10), loot("a", 1, 1)]])
                self.assertEqual(g.pages[2][1]["container_amount"], 30)
                self.assertIn("protected tabs (3)", g.notices[-1])

    # -- what the stash doesn't have yet -----------------------------------------------------------
    def test_a_new_item_goes_to_the_first_tab_with_room(self):
        g = Game([bag("new", 4), bag("new", 9, 1), bag("a", 3, 2)], [full(0), [loot("b", 1)], [loot("a", 1)]])
        self.press(g)
        self.assertEqual(g.pages[1], [loot("b", 1), loot("new", 10, 1), loot("new", 3, 2)])
        self.assertEqual(g.pages[2], [loot("a", 4)])
        self.assertEqual(g.bag, [])

    def test_a_new_item_into_an_empty_stash(self):
        g = Game([bag("new", 4), bag("vest", 1, 1, durability=62.5)], [[], []])
        self.press(g)
        self.assertEqual(g.pages, [[loot("new", 4), loot("vest", 1, 1, durability=62.5)], []])
        self.assertEqual(g.bag, [])

    def test_no_room_beside_its_kind_goes_elsewhere(self):
        g = Game([bag("a", 9)], [full(2), [loot("c", 1)]])
        self.press(g)
        self.assertEqual(g.pages, [full(0), [loot("c", 1), loot("a", 7, 1)]])
        self.assertEqual(g.bag, [])

    def test_single_items_go_beside_their_kind_first(self):
        g = Game([bag("vest", 1, 0, durability=40)], [[loot("b", 1)], [loot("vest", 1, 0, durability=40)]])
        self.press(g)
        self.assertEqual(g.pages[1], [loot("vest", 1, 0, durability=40), loot("vest", 1, 1, durability=40)])

    def test_a_new_item_skips_protected_tabs_and_uses_a_tab_with_a_container(self):
        box = loot("case", 1, container_amount=963)
        g = Game([bag("new", 4)], [[loot("gun", 1)], [box]])
        self.press(g)
        self.assertEqual(g.pages, [[loot("gun", 1)], [box, loot("new", 4, 1)]])
        self.assertEqual(g.writes, [])

    def test_guns_containers_quest_items_and_gun_ammo_stay(self):
        g = Game([bag("gun", 1, 0), bag("case", 1, 1, container_amount=5), bag("q", 1, 2), bag("shot", 5, 3)], [[]])
        g.quest, g.guns = {"q"}, {"primary": {"ammo_id": "shot"}}
        self.press(g)
        self.assertEqual((len(g.bag), g.pages), (4, [[]]))

    # -- keep in bag --------------------------------------------------------------------------------
    def test_a_kept_stack_stays_until_it_is_let_go(self):
        g = Game([bag("a", 3), bag("a", 4, 1), bag("new", 2, 2)], [[loot("a", 1)]])
        g.choose(g.bag[0])
        g.choose(g.bag[2])
        self.assertEqual(g.bag[0]["mod_data"]["__r3b"]["tr"][0], "lock")
        self.press(g)
        self.assertEqual([(r["item"], r["quantity"]) for r in g.bag], [("a", 3), ("new", 2)])
        self.assertEqual(g.pages[0], [loot("a", 5)])
        for row in list(g.bag):
            g.choose(row)
        self.press(g)
        self.assertEqual(g.bag, [])
        self.assertEqual(g.pages[0], [loot("a", 8), loot("new", 2, 1)])
        self.assertNotIn("mod_data", g.pages[0][1])

    def test_a_kept_stack_put_in_the_stash_doesnt_protect_its_tab(self):
        kept = {"quick_stack_keep": True, "__r3b": {"tr": ["lock", "#FFD040", 1]}}
        g = Game([bag("b", 2)], [[loot("a", 3, 0, mod_data=deepcopy(kept)), loot("b", 1, 1)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("a", 3, 0, mod_data=kept), loot("b", 3, 1)])
        self.assertNotIn("protected", g.notices[-1])

    def test_another_mods_badge_keeps_a_stack_in_the_bag(self):
        for data in ({"__r3b": {"tl": ["star", 1, 1]}}, {"roll": 3}, {"roll": 3, "__r3b": {}}):
            g = Game([bag("a", 3, 0, mod_data=deepcopy(data))], [[loot("a", 1)]])
            self.press(g)
            self.assertEqual(g.bag, [bag("a", 3, 0, mod_data=data)])

    def test_another_mods_badge_is_left_alone(self):
        for taken in (["tr"], ["tr", "tl"], ["tr", "tl", "bl", "br"]):
            badges = {c: ["star", 1, 1] for c in taken}
            g = Game([bag("a", 3, 0, mod_data={"__r3b": deepcopy(badges)})], [[loot("a", 1)]])
            g.choose(g.bag[0])
            self.assertEqual({c: b for c, b in g.bag[0]["mod_data"]["__r3b"].items() if c in taken}, badges)
            self.press(g)
            self.assertEqual(len(g.bag), 1)
            g.choose(g.bag[0])
            self.assertEqual(g.bag[0]["mod_data"], {"__r3b": badges})

    def test_the_padlock_and_the_menu_row(self):
        g = Game([], [[]])
        self.assertEqual(g.actions, [("Keep in bag on/off", "*")])
        w, h, frames = g.sprites["lock"]
        self.assertEqual((len(frames), len(frames[0])), (1, w * h))
        g.events["item_action"]({"item": "a"}, "Scrap")          # another row: nothing happens

    # -- containers -----------------------------------------------------------------------------
    def test_a_container_takes_everything_far_past_one_stack(self):
        g = Game([bag("a", 7), bag("a", 10, 1)], [[loot("b", 3)], [loot("b", 1), loot("case", 1, 1, container_amount=963.0)]])
        self.press(g)
        self.assertEqual(g.pages[1], [loot("b", 1), loot("case", 1, 1, container_amount=980.0)])
        self.assertEqual((g.bag, g.writes, g.saves), ([], [], ["chest", "chest"]))
        self.assertIn("17 items from 2 stacks", g.notices[-1])

    def test_an_empty_container_is_a_match(self):
        g = Game([bag("a", 7)], [[loot("case", 1, container_amount=0)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("case", 1, container_amount=7)])

    def test_containers_come_before_loose_stacks_on_any_tab(self):
        g = Game([bag("a", 7)], [[loot("a", 1)], [loot("a", 2), loot("case", 1, 1, container_amount=5)]])
        self.press(g)
        self.assertEqual(g.pages, [[loot("a", 1)], [loot("a", 2), loot("case", 1, 1, container_amount=12)]])

    def test_a_full_container_is_like_a_full_stack(self):
        box = loot("case", 1, 1, container_amount=99995)
        g = Game([bag("a", 9), bag("a", 9, 1)], [[loot("a", 1)], [loot("a", 8), box]])
        self.press(g)
        # 4 in the box, 2 on this tab's loose stack, 3 on tab 1's; then tab 1 has room for 6 more
        # and this tab gets the new stack
        self.assertEqual(g.pages[0], [loot("a", 10)])
        self.assertEqual(g.pages[1], [loot("a", 10), loot("case", 1, 1, container_amount=99999), loot("a", 3, 2)])
        self.assertEqual((g.bag, g.writes), ([], [0, 0]))

    def test_overflow_takes_free_space_on_the_containers_own_tab(self):
        g = Game([bag("a", 9)], [[loot("a", 10)], [loot("case", 1, container_amount=99999)]])
        self.press(g)
        self.assertEqual(g.pages, [[loot("a", 10)], [loot("case", 1, container_amount=99999), loot("a", 9, 1)]])
        self.assertEqual(g.writes, [])
        self.assertEqual(set(g.pages[1][1]), set(loot("a", 1)))   # the fields of a saved row

    def test_full_container_tab_without_space_leaves_the_rest(self):
        rows = [loot("case", 1, container_amount=99997)] + [loot("b", 10, i) for i in range(1, 88)]
        g = Game([bag("a", 9)], [rows])
        self.press(g)
        self.assertEqual(g.pages[0][0]["container_amount"], 99999)
        self.assertEqual(g.bag, [bag("a", 7)])

    def test_loose_stacks_beside_a_container_are_topped_up_in_place(self):
        box = loot("case", 1, 1, container_amount=963)
        g = Game([bag("b", 9), bag("c", 4, 1)], [[loot("b", 5), box, loot("c", 9, 2)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("b", 10), box, loot("c", 10, 2), loot("b", 4, 3), loot("c", 3, 4)])
        self.assertEqual((g.bag, g.writes), ([], []))

    def test_guns_cooked_food_and_foreign_data_beside_a_container_stay_as_they_are(self):
        rows = [loot("gun", 1, 0, weapon_fire_mode="auto"), loot("soup", 1, 1, created_from_player=True),
                loot("a", 2, 2, mod_data={"roll": 4}), loot("case", 1, 3, container_amount=700), loot("b", 1, 4, odd=1)]
        g = Game([bag("a", 5), bag("b", 2, 1)], [rows])
        g.categories["soup"] = "consumable"
        before = deepcopy(rows)
        self.press(g)
        self.assertEqual(g.pages[0][:3] + g.pages[0][4:5], before[:3] + before[4:])
        self.assertEqual(g.pages[0][3]["container_amount"], 705)
        self.assertEqual(g.writes, [])
        # a stack with foreign data is not topped up: a new one beside it
        self.assertEqual((g.bag, g.pages[0][5:]), ([], [loot("b", 2, 5)]))

    def test_worn_items_dont_go_into_a_container(self):
        g = Game([bag("a", 5, durability=60)], [[loot("case", 1, container_amount=3)]])
        self.press(g)
        self.assertEqual((g.pages[0][0]["container_amount"], g.bag), (3, []))
        self.assertEqual(g.pages[0][1:], [loot("a", 5, 1, durability=60)])

    def test_emptied_rows_in_the_stored_page_are_skipped(self):
        rows = [loot("b", 0, 0), loot("a", 0, 1), loot("case", 1, 2, container_amount=70), loot("c", 2, 3)]
        g = Game([bag("a", 5), bag("c", 9, 1)], [rows])
        self.press(g)
        # the new stack may use an emptied row's cell, so those rows go, as in the game's page writer
        self.assertEqual(g.pages[0], [loot("case", 1, 2, container_amount=75), loot("c", 10, 3), loot("c", 1, 0)])

    def test_emptied_rows_stay_when_no_stack_is_added(self):
        g = Game([bag("a", 5)], [[loot("b", 0, 0), loot("case", 1, 2, container_amount=70)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("b", 0, 0), loot("case", 1, 2, container_amount=75)])

    def test_a_refused_removal_puts_the_container_and_stacks_back(self):
        rows = [loot("case", 1, container_amount=99996), loot("a", 9, 1)]
        g = Game([bag("a", 8)], [rows])
        g.reject_removes.add(1)
        before = deepcopy(rows)
        self.press(g)
        self.assertEqual(g.pages[0], before)
        self.assertEqual(g.bag, [bag("a", 8)])
        self.assertEqual(g.saves, ["chest", "chest"])
        self.assertIn("cancelled", g.notices[-1])

    def test_a_container_changed_by_a_callback_is_not_overwritten(self):
        g = Game([bag("a", 1), bag("a", 1, 1)], [[loot("case", 1, container_amount=500)]])
        g.after_remove = lambda h: h.pages[0][0].update(container_amount=600)
        g.press()
        self.assertEqual(g.pages[0][0]["container_amount"], 600)
        self.assertEqual(g.bag, [bag("a", 1, 1)])

    def test_a_write_that_did_not_stick_is_undone(self):
        g = Game([bag("a", 5)], [[loot("case", 1, container_amount=500)]])

        def corrupt(host, page):
            if len(host.saves) == 1:
                host.pages[page][0]["container_amount"] = 501
        g.after_write = corrupt
        self.press(g)
        self.assertEqual((g.pages[0][0]["container_amount"], g.removes), (500, []))

    def test_a_stored_page_that_cant_be_reached_changes_nothing(self):
        g = Game([bag("a", 5)], [[loot("case", 1, container_amount=500)]])
        g.reject_live = True
        self.press(g)
        self.assertEqual((g.pages[0][0]["container_amount"], g.removes, len(g.bag)), (500, [], 1))

    def test_the_direct_write_refuses_a_tab_that_isnt_the_one_it_read(self):
        rows = [loot("case", 1, container_amount=500), loot("b", 3, 1)]
        g = Game([bag("a", 5)], [rows])
        self.press(g)
        for change in ({"item": "c"}, {"x": 32.5}, {"y": 16.5}):
            want = g.read(0)
            want[0]["container_amount"] = 900
            want[1].update(change)
            before = deepcopy(g.pages[0])
            self.assertIs(g.env.call("QkLiveSet", 0, want), False)
            self.assertEqual(g.pages[0], before)

    def test_a_changed_container_amount_counts_as_not_saved(self):
        g = Game([], [[loot("case", 1, container_amount=500)]])
        a, b = g.read(0), g.read(0)
        self.assertIs(g.env.call("QkSaved", a, b), True)
        b[0]["container_amount"] = 501
        self.assertIs(g.env.call("QkSaved", a, b), False)

    def test_the_games_mod_context_is_put_back(self):
        g = Game([bag("a", 5)], [[loot("case", 1, container_amount=500)]])
        self.press(g)
        self.assertIs(g.G["__Mods_Context_Current"], g.G["Mods_Data"]["Quick Stack"])
        self.assertNotIn("is_vec3", g.G)

    def test_two_containers_of_the_same_kind(self):
        g = Game([bag("a", 9)], [[loot("case", 1, container_amount=99998), loot("case", 1, 1, container_amount=2)]])
        self.press(g)
        self.assertEqual([r["container_amount"] for r in g.pages[0]], [99999, 10])

    def test_seeded_containers_conserve_everything(self):
        rng = random.Random(20261223)
        for trial in range(60):
            pages = []
            for _ in range(rng.randrange(1, 5)):
                rows, n = [], rng.choice((3, 12, 60, 87, 88))
                for slot in range(n):
                    kind = rng.choice(["a", "b", "c", "a", "b", "c", "case", "bbox", "gun"] if rng.random() < .3 else "abc")
                    extra = {"container_amount": rng.choice((0, 5, 963, 99990, 99999))} if kind in ("case", "bbox") else {}
                    rows.append(loot(kind, 1 if kind in ("case", "bbox", "gun") else rng.randint(1, 10), slot, **extra))
                pages.append(rows)
            src = [bag(rng.choice("abcd"), rng.randint(1, 10), slot) for slot in range(rng.randint(1, 8))]
            g = Game(src, pages)
            if rng.random() < .4:
                g.reject_removes = {rng.randint(1, 4)}
            old = deepcopy(pages)
            with self.subTest(trial=trial):
                self.press(g)
                for was, now in zip(old, g.pages):
                    self.assertGreaterEqual(len(now), len(was))
                    for a, b in zip(was, now):
                        self.assertEqual((a["item"], cell(a["x"]), cell(a["y"])), (b["item"], cell(b["x"]), cell(b["y"])))
                        self.assertLessEqual(a["quantity"], b["quantity"])
                        self.assertLessEqual(a.get("container_amount", 0), b.get("container_amount", 0))
                        self.assertLessEqual(b.get("container_amount", 0), 99999)

    def test_half_pixel_positions_are_kept_in_their_cells(self):
        for off in (0, 0.5):
            with self.subTest(off=off):
                rows = [loot("a", 8, 9), loot("b", 2, 87)]
                for row in rows:
                    row.update(x=cell(row["x"]) * 16 + off, y=cell(row["y"]) * 16 + off)
                g = Game([bag("a", 5, 3)], [rows])
                self.press(g)
                self.assertEqual(g.pages[0], [loot("a", 10, 9), loot("b", 2, 87), loot("a", 3)])
                self.assertEqual((g.bag, g.writes), ([], [0]))

    def test_trader_and_repair_fields_do_not_protect_a_tab(self):
        extra = dict(page="medication_and_food", min_level=0, crafting_module_id=12,
                     crafting_module_level=1, crafting_skill_id=False, crafting_skill_level=0,
                     crafting_items_array=["b"], crafting_item_quantity_array=[3])
        g = Game([bag("a", 2, **extra)], [[loot("a", 3), loot("vest", 1, 1, **extra)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("a", 5), loot("vest", 1, 1)])
        self.assertNotIn("protected", g.notices[-1])

    def test_cooked_food_is_never_rewritten(self):
        for own in (True, 1):
            with self.subTest(own=own):
                soup = loot("soup", 1, 1, created_from_player=own)
                g = Game([bag("a", 2), bag("soup", 1, 1, created_from_player=own)],
                         [[loot("a", 3), soup], [loot("a", 4), loot("soup", 1, 1)]])
                g.categories["soup"] = "consumable"
                self.press(g)
                self.assertEqual(g.writes, [1])
                self.assertEqual(g.pages[0], [loot("a", 3), soup])
                self.assertEqual(g.bag, [bag("soup", 1, 1, created_from_player=own)])
                self.assertIn("protected tabs (1)", g.notices[-1])

    def test_starter_items_do_not_protect_a_tab(self):
        g = Game([bag("a", 2, created_from_player=True)], [[loot("a", 3, created_from_player=True)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("a", 5)])

    def test_one_tab_or_one_stack_per_frame(self):
        g = Game([bag("a", 1), bag("b", 1, 1), bag("c", 1, 2)],
                 [[loot("a", 1), loot("b", 1, 1), loot("c", 1, 2)], []])
        g.draw(True, True)
        seen = []
        for _ in range(6):
            seen.append((g.reads, len(g.writes), len(g.removes)))
            self.assertEqual(len(g.writes), len(g.removes))
            g.draw()
        self.assertEqual(seen[:3], [(0, 0, 0), (1, 0, 0), (2, 0, 0)])
        self.assertEqual([w for _, w, _ in seen[3:]], [1, 2, 3])
        self.assertIn("3 items from 3 stacks", g.notices[-1])

    def test_stale_stack_is_caught_before_any_write(self):
        g = Game([bag("a", 2)], [[loot("a", 4)]])
        g.draw(True, True)
        g.bag[0] = bag("a", 1)
        for _ in range(4):
            g.draw()
        self.assertEqual((g.writes, g.bag), ([], [bag("a", 1)]))
        self.assertIn("cancelled", g.notices[-1])

    def test_protection_is_checked_again_for_each_stack(self):
        for change in (lambda h: h.needs.update(b=[{"kind": "quest"}]),
                       lambda h: h.guns.update(primary={"ammo_id": "b"})):
            g = Game([bag("a", 1), bag("b", 1, 1)], [[loot("a", 1), loot("b", 1, 1)]])
            g.after_remove = change
            self.press(g)
            self.assertEqual(g.bag, [bag("b", 1, 1)])
            self.assertIn("stored 1 item ", g.notices[-1])

    def test_finished_job_is_not_reported_as_stopped(self):
        g = Game([bag("a", 1)], [[loot("a", 1)]])
        for _ in range(3):
            g.draw(not g.reads and not g.bag_reads)
        self.assertEqual(g.bag, [])
        g.open = True
        g.draw()
        self.assertIn("stored 1 item ", g.notices[-1])

    def test_interrupted_between_stacks(self):
        for attr, value in [("open", True), ("hub", False), ("player", False)]:
            for frames in range(5):
                with self.subTest(attr=attr, frames=frames):
                    g = Game([bag("a", 1), bag("b", 1, 1), bag("c", 1, 2)],
                             [[loot("a", 1), loot("b", 1, 1), loot("c", 1, 2)]])
                    before = g.totals()
                    g.draw(True, True)
                    for _ in range(frames):
                        g.draw()
                    done = len(g.writes)
                    setattr(g, attr, value)
                    for _ in range(5):
                        g.draw()
                    self.assertEqual(before, g.totals())
                    self.assertEqual(len(g.writes), done)
                    self.assertIn("Press F10 again" if frames < 4 else "stored 3 items", g.notices[-1])
                    setattr(g, attr, not value)
                    for _ in range(5):
                        g.draw()
                    self.assertEqual(len(g.writes), done)
                    self.press(g)
                    self.assertEqual(g.bag, [])

    def test_hub_entry_drops_a_running_job(self):
        g = Game([bag("a", 1)], [[loot("a", 1)]])
        g.draw(True, True)
        g.events["enter_hub"]()
        for _ in range(8):
            g.draw()
        self.assertEqual(g.writes, [])

    def test_error_does_not_repeat_every_frame(self):
        g = Game([bag("a", 1)], [[loot("a", 1)]])
        g.after_write = lambda host, page: 1 / 0
        g.draw(True, True)
        g.draw()
        with self.assertRaises(Exception):
            g.draw()
        for _ in range(5):
            g.draw()
        self.assertEqual(len(g.writes), 1)

    def test_open_raid_and_menu_never_queue(self):
        for attr, value in [("open", True), ("hub", False), ("player", False)]:
            with self.subTest(attr=attr):
                g = Game([bag("a", 1)], [[loot("a", 2)]])
                setattr(g, attr, value)
                g.press()
                setattr(g, attr, not value)
                for _ in range(5):
                    g.draw()
                self.assertEqual((g.reads, g.bag_reads, g.writes), (0, 0, []))
                self.press(g)
                self.assertEqual(g.writes, [0])

    def test_three_closed_draws_before_a_new_press(self):
        for blocked in range(3):
            g = Game([bag("a", 1)], [[loot("a", 2)]])
            g.open = True
            g.draw()
            g.open = False
            for i in range(3):
                g.draw(i == blocked, i == blocked)
            self.assertEqual(g.reads, 0)
            g.draw()
            self.press(g)
            self.assertEqual(g.writes, [0])

    def test_idle_and_key_repeat(self):
        g = Game([bag("a", 1)], [[loot("a", 2)]])
        for _ in range(100):
            g.draw()
        self.assertEqual((g.reads, g.bag_reads), (0, 0))
        g.draw(True, True)
        g.bag.append(bag("a", 1, 1))
        g.draw(True, True)
        g.draw(False, True)
        self.assertEqual(g.writes, [0])
        g.draw()
        self.press(g)
        self.assertEqual(g.writes, [0, 0])

    def test_api_and_language(self):
        old = Game([], [], version=4)
        self.assertFalse(old.events)
        self.assertIn("API 5", old.notices[0])
        g = Game([bag("a", 3)], [[loot("a", 1)]])
        g.lang = "korean"
        self.press(g)
        self.assertIn("3개", g.notices[-1])
        g = Game([bag("a", 3)], [[loot("a", 1)]])
        g.lang = "corean"
        self.press(g)
        self.assertIn("3개", g.notices[-1])

    def test_every_notice_in_every_language(self):
        for lang, at in LANGUAGES.items():
            for name, texts in NOTICES.items():
                with self.subTest(lang=lang, notice=name):
                    g = situation(name, lang)
                    self.assertEqual(g.notices[-1], texts[at])
                    self.assertIn(texts[0], g.logs)              # the log stays English
                    self.assertLessEqual(len(g.notices[-1]), 200)
                    if at:
                        self.assertEqual(re.findall("[A-Za-z]{2,}", texts[at].replace("Quick Stack", "")), [])

    def test_every_text_has_every_language(self):
        """Each call hands over four texts, and no Traditional one borrows a Simplified character."""
        source = (ROOT / "mod" / "init.script").read_text(encoding="utf-8")
        calls = [line for line in source.splitlines() if 'QkNotice("' in line]
        self.assertEqual(len(calls), 5)
        pairs = []
        for line in calls:
            texts = re.findall('"([^"]*)"', line)
            self.assertEqual(len(texts), 4, line)
            pairs.append(texts[2:])
        for name in ("_zh", "_zht"):
            self.assertEqual(len(re.findall(rf"(?:let )?\b{name} = ", source)), 5, name)
        pairs += [texts[2:] for texts in list(NOTICES.values()) + [KEEP]]
        for simplified, traditional in pairs:
            self.assertNotEqual(simplified, traditional)
            traditional.encode("big5")       # Taiwan's character set: a Simplified form raises here
        self.assertEqual({len(texts) for texts in list(NOTICES.values()) + [KEEP]}, {4})

    def test_the_menu_row_follows_the_language(self):
        for lang, at in LANGUAGES.items():
            g = Game([], [[]], lang=lang)
            self.assertEqual(g.actions, [(KEEP[at], "*")], lang)
        for lang, at in list(LANGUAGES.items()) * 2:
            g.switch(lang)
            self.assertEqual(g.actions, [(KEEP[at], "*")], lang)
        # a language that another mod brings later, without the event
        g.lang = "english"
        g.events["enter_hub"]()
        self.assertEqual(g.actions, [(KEEP[0], "*")])
        g.lang = "corean"
        g.events["enter_hub"]()
        self.assertEqual(g.actions, [(KEEP[1], "*")])

    def test_the_mark_works_by_every_name(self):
        for name in KEEP:
            g = Game([bag("a", 3)], [[loot("a", 1)]])
            g.events["item_action"](g.bag[0], name)
            self.press(g)
            self.assertEqual(len(g.bag), 1, name)
            g.events["item_action"](g.bag[0], name)
            self.press(g)
            self.assertEqual(g.bag, [], name)

    def test_notices_follow_a_switch(self):
        g = Game([], [[]])
        for lang, at in LANGUAGES.items():
            g.switch(lang)
            g.press()
            self.assertEqual(g.notices[-1], NOTICES["nothing"][at], lang)

    def test_quality_of_life_protect(self):
        for flag, left in ((False, 0), (True, 1)):
            g = Game([bag("a", 4, fs_scrap_protected=flag)], [[loot("a", 3)]])
            self.press(g)
            self.assertEqual(len(g.bag), left, flag)
            g = Game([bag("a", 4)], [[loot("a", 3), loot("z", 1, 5, fs_scrap_protected=flag)]])
            self.press(g)
            self.assertEqual(len(g.bag), left, flag)

    def test_coop_owner_local(self):
        cfg = configparser.ConfigParser()
        cfg.read(ROOT / "mod" / "meta.ini")
        self.assertEqual(cfg["mod"]["coop"].strip('"'), "required")
        a = Game([bag("a", 2)], [[loot("a", 6)]])
        b = Game([bag("a", 1)], [[loot("a", 8)]])
        self.press(b)
        self.assertEqual(a.pages, [[loot("a", 6)]])
        self.press(a)
        self.assertEqual(a.pages, [[loot("a", 8)]])
        self.assertEqual(b.pages, [[loot("a", 9)]])

    def test_second_write_rejected_rolls_back_first(self):
        g = Game([bag("a", 6)], [[loot("a", 7)], [loot("a", 7)]])
        g.reject_writes.add(2)
        self.press(g)
        self.assertEqual(g.pages, [[loot("a", 7)], [loot("a", 7)]])
        self.assertEqual(g.writes, [0, 1, 0])
        self.assertEqual(g.removes, [])

    def test_remove_rejected_undo_every_page_in_reverse(self):
        g = Game([bag("a", 7)], [[loot("a", 9)], [loot("a", 6)]])
        g.reject_removes.add(1)
        before = deepcopy(g.pages)
        self.press(g)
        self.assertEqual(g.pages, before)
        self.assertEqual(g.writes, [0, 1, 1, 0])
        self.assertIn("cancelled", g.notices[-1])

    def test_rollback_failure_warns_and_halts(self):
        g = Game([bag("a", 1), bag("a", 2, 1)], [[loot("a", 1)]])
        g.reject_removes.add(1)
        g.reject_writes.add(2)
        g.press()
        self.assertEqual(len(g.removes), 1)
        self.assertIn("Check your bag", g.notices[-1])

    def test_write_readback_mismatch_rolls_back(self):
        g = Game([bag("a", 2)], [[loot("a", 2), loot("other", 8, 1)]])
        def corrupt(host, page):
            if len(host.writes) == 1:
                host.pages[page][-1]["quantity"] -= 1
        g.after_write = corrupt
        self.press(g)
        self.assertFalse(g.removes)
        self.assertEqual(g.writes, [0, 0])

    def test_newer_source_stays_in_bag(self):
        g = Game([bag("a", 2), bag("b", 3, 1)], [[loot("a", 4), loot("b", 4, 1)]])
        g.after_remove = lambda h: h.bag[0].update(mod_data={"bound": True})
        self.press(g)
        self.assertEqual(len(g.removes), 1)
        self.assertTrue(g.bag[0]["mod_data"]["bound"])
        self.assertEqual(g.pages[0], [loot("a", 6), loot("b", 4, 1)])

    def test_stack_with_a_new_quantity_stays_in_bag(self):
        g = Game([bag("a", 2), bag("b", 3, 1)], [[loot("a", 4), loot("b", 4, 1)]])
        g.after_remove = lambda h: h.bag[0].update(quantity=5)
        g.press()
        self.assertEqual((len(g.removes), g.bag), (1, [bag("b", 5, 1)]))
        self.assertIn("cancelled", g.notices[-1])

    def test_unrelated_limit_lowered_during_a_press(self):
        g = Game([bag("a", 1), bag("b", 1, 1)],
                 [[loot("a", 2), loot("b", 2, 1), loot("c", 10, 2)]])
        g.after_remove = lambda host: host.limits.update(c=3)
        self.press(g)
        self.assertEqual(g.writes, [0])
        self.assertEqual(g.pages[0][-1]["quantity"], 10)
        self.assertEqual(g.bag, [bag("b", 1, 1)])

    def test_page_changed_by_inventory_callback_is_not_overwritten(self):
        g = Game([bag("a", 1), bag("b", 1, 1)], [[loot("a", 1)], [loot("b", 1)]])
        g.after_remove = lambda host: host.pages[1].append(loot("gift", 2, 1))
        g.press()
        self.assertEqual(g.writes, [0])
        self.assertEqual(g.bag, [bag("b", 1, 1)])
        self.assertEqual(g.pages[1], [loot("b", 1), loot("gift", 2, 1)])

    def test_full_stash_skips_repeated_search(self):
        g = Game([bag("a", 4, i) for i in range(88)],
                 [[loot("a", 10, i) for i in range(88)] for _ in range(14)])
        self.press(g)
        self.assertEqual(g.reads, 14)
        self.assertEqual(g.writes, [])

    def test_cache_includes_previous_overflow_and_grid(self):
        g = Game([bag("a", 8), bag("b", 8, 1), bag("a", 4, 2)],
                 [[loot("a", 10), loot("b", 10, 1)]])
        self.press(g)
        self.assertEqual(g.pages[0], [loot("a", 10), loot("b", 10, 1), loot("a", 10, 2),
                                      loot("b", 8, 3), loot("a", 2, 4)])

    def test_invalid_recovery_is_left_untouched(self):
        g = Game([bag("a", 2)], [[loot("a", 3)]])
        g.data["remainder"] = {"item": "a", "quantity": 1, "durability": 110}
        self.press(g)
        self.assertEqual(g.writes, [])
        self.assertIn("remainder", g.data)

    def test_concurrent_same_item_reward_cannot_swallow_remainder(self):
        g = Game([bag("a", 5)], [full()])
        g.after_remove = lambda h: h.bag.append(bag("a", 1, 1))
        before = g.totals()
        g.press()
        self.assertEqual(g.totals()["a", 100], before["a", 100] + 1)
        self.assertEqual(quantity(g.bag, "a"), 5)
        self.assertIn("Check your bag", g.notices[-1])

    def test_partial_return_retry_on_current_save_with_changed_limit(self):
        g = Game([bag("a", 8)], [full(2)])
        g.reject_adds = True
        self.press(g)
        self.assertEqual(g.data["remainder"]["quantity"], 6)
        self.press(g)
        self.assertEqual(len(g.removes), 1)
        self.assertIn("F10", g.notices[-1])
        reloaded = Game(g.bag, g.pages)
        reloaded.data = deepcopy(g.data)
        reloaded.limits["a"] = 4
        self.press(reloaded)
        self.assertEqual(reloaded.data, {})
        self.assertEqual([i["quantity"] for i in reloaded.bag], [4, 2])
        self.assertEqual(reloaded.writes, [])
        self.press(reloaded)
        self.assertEqual(len(reloaded.adds), 2)

    def test_no_leaked_debt_after_save_switch(self):
        g = Game([bag("a", 5)], [full(2)])
        g.reject_adds = True
        self.press(g)
        g.data, g.pages, g.bag = {}, [[]], []
        g.reject_adds = False
        g.events["enter_hub"]()
        for _ in range(3):
            g.draw()
        self.press(g)
        self.assertEqual(g.bag, [])

    def test_seeded_cross_tab_conservation_and_priority(self):
        rng = random.Random(1782120)
        for trial in range(36):
            pages = []
            for _ in range(rng.randrange(1, 5)):
                n = rng.choice((0, 1, 6, 24, 87, 88))
                pages.append([loot(rng.choice("abc"), rng.randint(1, 10), slot)
                              for slot in range(n)])
            src = [bag(rng.choice("abcd"), rng.randint(1, 10), slot)
                   for slot in range(rng.randint(1, 5))]
            g = Game(src, pages)
            expected = deepcopy(pages)
            remaining = 0
            for row in src:
                key, left = row["item"], row["quantity"]
                matches = [p for p in expected if any(i["item"] == key for i in p)]
                for p in matches:
                    for i in p:
                        if i["item"] == key:
                            add = min(10 - i["quantity"], left)
                            left -= add
                            i["quantity"] += add
                for p in matches:
                    if left and len(p) < 88:
                        p.append(loot(key, left, len(p)))
                        left = 0
                for p in expected:                               # then any tab with room, in order
                    if left and len(p) < 88:
                        p.append(loot(key, left, len(p)))
                        left = 0
                remaining += left
            with self.subTest(trial=trial):
                self.press(g)
                self.assertEqual(expected, g.pages)
                self.assertEqual(remaining, sum(i["quantity"] for i in g.bag))


if __name__ == "__main__":
    unittest.main()
