"""Korean, Simplified and Traditional Chinese text: chosen when shown, on the machine that shows it.

Run:  python -B -m unittest discover -s tests -v      (SS_MOD_DIR=... for another build)
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zsmock  # noqa: E402
from test_mod import Base, TAB, TAKE_TRACKED, cell  # noqa: E402

KEY = "shared_stash_coop_key"
HANGUL = re.compile("[\uac00-\ud7a3]")
HAN = re.compile("[\u4e00-\u9fff]")
# the game language -> what the mod speaks in it
SPEAKS = {"korean": "ko", "corean": "ko", "chinese_simplified": "zh", "chinese_traditional": "zht",
          "english": "en", "german": "en"}
FOREIGN = [l for l in SPEAKS if SPEAKS[l] != "en"]
T = {
    "action": {"en": "shared_stash_coop.put", "ko": "공유 보관함에 넣기", "zh": "放入共享库存", "zht": "放入共享儲藏"},
    "tab": {"en": "Shared", "ko": "공유", "zh": "共享", "zht": "共享"},
    "tracked": {"en": "Take tracked", "ko": "추적 물품 꺼내기", "zh": "取出追踪物品", "zht": "取出追蹤物品"},
    "tooltip": {"en": "In shared stash: 3", "ko": "공유 보관함: 3", "zh": "共享库存：3", "zht": "共享儲藏：3"},
    "key": {"en": "Old shared stash key", "ko": "예전 공유 보관함 열쇠", "zh": "旧的共享库存钥匙", "zht": "舊的共享儲藏鑰匙"},
    "of": {"en": "Shared stash of Host", "ko": "Host의 공유 보관함", "zh": "Host的共享库存", "zht": "Host的共享儲藏"},
    "offline": {"en": "Offline", "ko": "오프라인", "zh": "离线", "zht": "離線"},
    "quest": {"en": "Quest items can't go in the shared stash.", "ko": "임무 물품은 공유 보관함에 넣을 수 없습니다.",
              "zh": "任务物品无法放入共享库存。",
             "zht": "任務物品無法放入共享儲藏。"},
    "wait": {"en": "Waiting for the host's shared stash...", "ko": "호스트의 공유 보관함을 기다리는 중...",
             "zh": "正在等待主机的共享库存……",
             "zht": "正在等待主機的共享儲藏……"},
    "page": {"en": "The shared stash opens over an empty stash page: open page 2, then Shared.",
             "ko": "공유 보관함은 빈 보관함 페이지에서만 열립니다. 2페이지를 연 다음 공유 탭을 누르세요.",
             "zh": "共享库存只能在空的库存页上打开：请打开第2页，再点击“共享”。",
             "zht": "共享儲藏只能在空的儲藏頁面上開啟：請開啟第 2 頁，再點擊「共享」。"},
    "supply": {"en": "Shared stash: taking 7 Name of bolts for what you track.",
               "ko": "공유 보관함에서 추적 중인 목표에 필요한 물품을 꺼냅니다: Name of bolts 7개",
               "zh": "共享库存：正在为追踪目标取出7个Name of bolts。",
             "zht": "共享儲藏：正在為追蹤目標取出 7 個Name of bolts。"},
    "drop": {"en": "The shared stash is full: the item goes back to your bag.",
             "ko": "공유 보관함이 가득 찼습니다. 물품을 가방으로 돌려보냅니다.", "zh": "共享库存已满，物品将退回背包。",
             "zht": "共享儲藏已滿，物品將退回背包。"},
}


def source():
    """init.script without its comments."""
    with open(os.path.join(zsmock.MOD_DIR, "init.script"), encoding="utf-8", newline="") as f:
        raw = f.read()
    return raw, "\n".join(re.sub(r'^((?:[^"\-]|"[^"]*"|-(?!-))*)--.*$', r"\1", l) for l in raw.replace("\r\n", "\n").split("\n"))


def calls(src, name):
    """(position, end, [argument, ...]) of each call of `name`."""
    for m in re.finditer(r"(?<!\w)" + name + r"\(", src):
        i, depth, quoted, args, start = m.end(), 0, False, [], m.end()
        while True:
            c = src[i]
            if c == '"':
                quoted = not quoted
            elif not quoted and c in "([{":
                depth += 1
            elif not quoted and c in ")]}" and depth:
                depth -= 1
            elif not quoted and (c == ")" or (c == "," and depth == 0)):
                args.append(src[start:i].strip())
                start = i + 1
                if c == ")":
                    break
            i += 1
        yield m.start(), i, args


def only_in():
    """{"zh": Han characters that only the Simplified texts use, "zht": ... only the Traditional}"""
    src = source()[1]
    used = {"zh": set(HAN.findall(T["action"]["zh"])), "zht": set(HAN.findall(T["action"]["zht"]))}
    for name in ("SsT", "SsSay"):
        for _, _, args in calls(src, name):
            for sp, i in (("zh", 2), ("zht", 3)):
                used[sp].update(HAN.findall(args[i]) if len(args) > i else [])
    return {"zh": used["zh"] - used["zht"], "zht": used["zht"] - used["zh"]}


ONLY_IN = only_in()


def own(text):
    """The mod's part of a text: without the names of items, players and the mod."""
    return re.sub(r"Name of \w+|Host|G1|Shared Stash", "", text)


class LangBase(Base):
    def assertSpeaks(self, text, sp):
        t = own(text)
        self.assertNotIn("undefined", text)
        if sp == "en":
            self.assertTrue(t.isascii(), text)
            return
        self.assertIsNone(re.search("[A-Za-z]", t), "English in %r" % text)
        self.assertIsNone((HAN if sp == "ko" else HANGUL).search(t), text)
        if sp in ("zh", "zht"):
            other = "zht" if sp == "zh" else "zh"
            self.assertEqual(ONLY_IN[other] & set(t), set(), "the other Chinese in %r" % text)
        if re.sub(r"[\d.?%\s]", "", t):
            self.assertRegex(t, HANGUL if sp == "ko" else HAN)

    def shown(self, m):
        """Everything drawn or announced since the last call."""
        out = [t for t, _ in m.texts] + list(m.notices)
        m.texts.clear()
        m.notices.clear()
        return out

    def call(self, m, fn, *a):
        return m.env.call(m.env.globals[fn], *a)

    def label(self, m):
        return [a for a, _ in m.actions]


class LangTests(LangBase):
    def test_labels_and_names(self):
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, a = self.solo(lang=lang)
                self.assertEqual(self.label(a), [T["action"][sp]])
                self.assertEqual(a.item_names[KEY], T["key"][sp])
                self.assertSpeaks(a.item_descs[KEY], sp)
                self.deposit(a, a.give("bandage", 3))
                s.run(1.0)
                self.shown(a)
                a.frame()
                got = self.shown(a)
                self.assertIn(T["tab"][sp], got)
                self.assertIn(T["tracked"][sp], got)
                self.assertEqual(a.tooltip_lines({"item": "bandage"}), [T["tooltip"][sp]])
                a.mouse = [float(cell(0, 0)[0]), float(cell(0, 0)[1]), False]
                a.frame()
                got = self.shown(a)
                self.assertIn("Name of bandage", got)
                for t in got:
                    self.assertSpeaks(t, sp)

    def test_a_tour_of_the_screen_leaks_no_other_language(self):
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, a = self.solo(lang=lang, bag_cells=20)
                a.stash[0].append({"item": "bolts", "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0})
                a.stash[2].append({"item": KEY, "quantity": 1.0, "durability": 100.0, "x": 0.0, "y": 0.0, "rotation": 0.0})
                a.fire("enter_hub")
                s.run(2.0)
                a.open_stash()
                a.frame()
                a.click(*TAB)  # a page with an item: says which page is empty
                got = self.shown(a)
                self.assertIn(T["page"][sp], got)
                a.stash_page = 1
                self.open_shared(a)
                a.click(*TAKE_TRACKED)
                a.drop_on(a.give("ak74", durability=40), *cell(0, 0))
                a.fire("item_action", a.give("quest_doc"), T["action"][sp])
                a.frame()
                got += self.shown(a)
                self.assertIn(T["quest"][sp], got)
                a.fire("item_action", a.give("long_pole"), T["action"][sp])
                a.frame()
                a.fire("item_action", a.give("container_scrap_material", container_amount=9.0), T["action"][sp])
                s.run(1.0)
                a.mouse = [float(cell(1, 1)[0]), float(cell(1, 1)[1]), False]
                a.frame()  # the gun's own tooltip: durability
                a.stash_page = 0
                a.frame()  # the panel closes over a page with an item
                got += self.shown(a)
                self.assertGreater(len(set(got)), 15)
                for t in got:
                    self.assertSpeaks(t, sp)
                self.assertTrue(all(own(l).isascii() for l in a.logs), "the log is not in English")

    def test_every_refusal(self):
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, a = self.solo(lang=lang)
                for fn, codes in (("SsSayWhy", ("full", "quest", "big", "size", "bad", None)),
                                  ("SsSayRefusal", ("oldkey", "quest", "filled", "size", "big", "item"))):
                    for c in codes:
                        a.notices.clear()
                        a.logs.clear()
                        self.call(a, fn, c)
                        self.assertEqual(len(a.notices), 1)
                        self.assertSpeaks(a.notices[0], sp)
                        self.assertTrue(a.logs[0].isascii())
                        if (fn, c) == ("SsSayWhy", "full"):
                            self.assertEqual(a.notices[0], T["drop"][sp])

    def test_supply_message_names_the_item(self):
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, a = self.solo(lang=lang)
                self.deposit(a, a.give("bolts", 20))
                s.run(1.0)
                a.close_inventory()
                a.frame()
                self.shown(a)
                a.tracked["bolts"] = [{"kind": "craft", "need": 7}]
                s.run(3.0)
                self.assertEqual(self.shown(a), [T["supply"][sp]])
                self.assertIn(T["supply"]["en"], " ".join(a.logs))

    def test_waiting_for_the_host_and_its_name(self):
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, host, (g,) = self.coop(lang=lang)
                self.open_shared(g)
                g.frame()
                self.assertIn(T["of"][sp], self.shown(g))
                g.local_state.clear()
                g.env.globals["ss_view_dirty"] = True
                g.frame()
                got = self.shown(g)
                self.assertIn(T["wait"][sp], got)
                self.assertIn(T["offline"][sp], got)
                for t in got:
                    self.assertSpeaks(t, sp)

    def test_status_line(self):
        want = {"ret": {"en": "Bag full: 1", "ko": "가방 가득: 1", "zh": "背包已满：1", "zht": "背包已滿：1"},
                "send": {"en": "Syncing 1", "ko": "동기화 중: 1", "zh": "同步中：1", "zht": "同步中：1"},
                "other": {"en": "1 waiting", "ko": "대기 중: 1", "zh": "等待中：1", "zht": "等待中：1"}}
        for lang, sp in SPEAKS.items():
            s, a = self.solo(lang=lang)
            lid = a.g("ss_meta")["lid"]
            for st, w in want.items():
                with self.subTest(lang=lang, st=st):
                    r = {"o": "o1", "lid": "L?" if st == "other" else lid, "k": "put",
                         "st": "ret" if st == "ret" else "send", "a": {}}
                    a.env.globals["ss_journal"] = [zsmock._to_cat(r)]
                    self.assertEqual(self.call(a, "SsStatusText"), w[sp])
            a.env.globals["ss_journal"] = []

    # -- fonts ------------------------------------------------------------------------------
    def test_fonts(self):
        """The bundled font has only Latin letters: other text is drawn AND measured in the game's."""
        for lang, sp in SPEAKS.items():
            with self.subTest(lang=lang):
                s, a = self.solo(lang=lang)
                self.deposit(a, a.give("bolts", 30))
                a.texts.clear()
                a.widths.clear()
                a.frame()
                labels = {T["tab"][sp], T["tracked"][sp]}
                for seen in (a.texts, a.widths):
                    self.assertLessEqual(labels, {t for t, _ in seen})
                    for t, f in seen:
                        if t in labels:
                            self.assertEqual(f, 1.0 if sp == "en" else None, t)
                        if not t.isascii():
                            self.assertIsNone(f, t)
                        if t.isdigit():
                            self.assertEqual(f, 1.0, t)
                self.assertIsNone(a.font)

    # -- a switch of language ----------------------------------------------------------------
    def test_a_switch_mid_session(self):
        s, a = self.solo()
        self.open_shared(a)
        a.fire("item_action", a.give("quest_doc"), T["action"]["en"])
        a.frame()
        self.assertIn(T["quest"]["en"], self.shown(a))
        for lang in FOREIGN + ["german"] + FOREIGN[::-1] + ["english"]:
            sp = SPEAKS[lang]
            a.set_lang(lang)
            self.assertEqual(self.label(a), [T["action"][sp]])
            self.assertEqual(a.item_names[KEY], T["key"][sp])
            self.assertSpeaks(a.item_descs[KEY], sp)
            self.shown(a)
            a.frame()  # also: a message in the old language is gone
            got = self.shown(a)
            self.assertIn(T["tab"][sp], got)
            for t in got:
                self.assertSpeaks(t, sp)
            a.fire("item_action", a.give("quest_doc"), T["action"][sp])

    def test_a_switch_in_a_raid_adds_no_entry(self):
        s, a = self.solo(lang="korean")
        a.in_hub = False
        a.fire("map_generated", "forest", None, True)
        self.assertEqual(self.label(a), [])
        a.set_lang("english")
        self.assertEqual(self.label(a), [])
        a.in_hub = True
        a.fire("enter_hub")
        self.assertEqual(self.label(a), [T["action"]["en"]])

    def test_a_language_that_came_after_the_mod(self):
        # another mod adds it later, with no language_changed: the hideout puts it right
        s, a = self.solo()
        a.lang = "corean"
        a.fire("enter_hub")
        self.assertEqual(self.label(a), [T["action"]["ko"]])
        self.assertEqual(a.item_names[KEY], T["key"]["ko"])

    def test_the_menu_entry_works_under_every_name(self):
        s, a = self.solo()
        a.open_stash()
        a.frame()
        for n, name in enumerate(T["action"].values()):
            a.fire("item_action", a.give("ak74"), name)
            s.run(1.0)
            self.assertEqual(len(a.ledger_entries()), n + 1, name)
        a.fire("item_action", a.give("ak74"), "Scrap")
        self.assertEqual(len(a.ledger_entries()), len(T["action"]))

    # -- machines with different languages ----------------------------------------------------
    def test_a_squad_of_two_languages(self):
        s, host, (g,) = self.coop()
        host.set_lang("corean")
        for m, sp in ((host, "ko"), (g, "en")):
            self.open_shared(m)
            m.drop_on(m.give("bolts", 5), *cell(3, 3 if m is g else 5))
        s.run(2.0)
        self.assertEqual(host.units("bolts"), 10)
        self.shown(g)
        self.shown(host)
        # the host refuses a guest's item: the guest is told in its own language, by the code alone
        orig = host.stack_override
        self.call(g, "SsQueueRecord", self.call(g, "SsCurrentLid"), "put",
                  zsmock._to_cat({"page": 0, "x": -1, "y": -1, "loot": {"item": "quest_doc", "quantity": 1}}))
        s.run(2.0)
        got = self.shown(g)
        self.assertIn(T["quest"]["en"], got)
        for t in got:
            self.assertSpeaks(t, "en")
        for t in self.shown(host):
            self.assertSpeaks(t, "ko")
        self.assertEqual(host.stack_override, orig)
        self.assertTrue(repr(s.state).isascii())
        self.assertTrue(repr(host.files["ledger"]).isascii())


class SourceTests(unittest.TestCase):
    """init.script itself: every text has all its languages, and none is left out."""

    @classmethod
    def setUpClass(cls):
        cls.raw, cls.src = source()

    def test_every_text_has_every_language(self):
        n = 0
        for name in ("SsT", "SsSay"):
            for pos, _, args in calls(self.src, name):
                self.assertEqual(len(args), 4, args)
                if args[0] in ("_en", "SS_ACTION"):
                    self.assertEqual(len(set(args)), 4, args)  # passes all four on
                    continue
                n += 1
                with self.subTest(args=args):
                    lit = ["".join(re.findall('"([^"]*)"', a)) for a in args]
                    self.assertTrue(lit[0].isascii())
                    self.assertRegex(lit[1], HANGUL)
                    self.assertNotRegex(lit[1], HAN)
                    for zh in lit[2:]:
                        self.assertRegex(zh, HAN)
                        self.assertNotRegex(zh, HANGUL)
                        # full-width punctuation in Chinese
                        self.assertNotRegex(zh, r"[,;:!?()]")
                    # each Chinese is in its own script: GB 2312 has no Traditional-only
                    # characters, Big5 no Simplified-only ones
                    lit[2].encode("gb2312")
                    lit[3].encode("big5")
                    # the same values are put in
                    val = [sorted(re.sub(r"_(ko|zht?)\b", "", v) for v in re.findall(r"(?<![\w\"])(?:_|Ss)\w+", re.sub('"[^"]*"', '""', a))) for a in args]
                    if args[0] != "_t":
                        self.assertEqual(val[0], val[1])
                        self.assertEqual(val[0], val[2])
                        self.assertEqual(val[0], val[3])
        self.assertGreater(n, 50)

    def test_no_text_is_left_in_english_only(self):
        spans = [(p, e) for name in ("SsT", "SsSay", "SsLog", "ModLog") for p, e, _ in calls(self.src, name)]
        left = []
        for m in re.finditer('"([^"\n]*)"', self.src):
            t = m.group(1)
            if re.search(r"[A-Za-z]", t) and (" " in t.strip() or t[:1].isupper()):
                if not any(p < m.start() < e for p, e in spans):
                    left.append(t)
        allowed = {
            "Shared Stash (Co-op) needs ZERO Sievert Mod API 5 or newer.",  # LanguageGetCurrent needs API 5 too
            "An old shared stash key is on stash page ",  # _t, logged and then shown through SsT
            ": move it to your bag and it goes on your next visit to the hideout.",
            "player inventory", "quick slot", "weapon slot", "armor slot", "backpack slot", "headset slot",
            "L", "Ag",
        }
        self.assertEqual([t for t in left if t not in allowed], [])

    def test_the_file(self):
        self.assertFalse(self.raw.startswith("\ufeff"))
        self.assertEqual(self.raw.count("\n"), self.raw.count("\r\n"))


class StrictLangTests(LangTests):
    STRICT = True


if __name__ == "__main__":
    unittest.main()
