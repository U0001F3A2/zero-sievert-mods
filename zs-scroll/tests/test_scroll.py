"""Scroll Everything against a model of the game's screens, written after its bytecode (VM/data.win).

A frame is the game's step (it reads the wheel first: the workbench's pages, ux_bench_step@25176-25876)
and then draw_gui. Every test runs twice: `and`/`or` short-circuiting, and both sides evaluated.
A model, not the game.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import catspeak  # noqa: E402

SCRIPT = os.path.join(ROOT, "mod", "init.script")


class Eager(catspeak.ModEnv):
    pass


_logical = catspeak.ModEnv._ev_Logical


def _ev_logical(self, node, frame):
    if type(self) is Eager and node.op in ("and", "or"):
        a = self._truth(self._eval(node.left, frame), frame, node, node.op)
        b = self._truth(self._eval(node.right, frame), frame, node, node.op)
        return (a and b) if node.op == "and" else (a or b)
    return _logical(self, node, frame)


catspeak.ModEnv._ev_Logical = _ev_logical


class Method:
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, env, *a):
        v = self.fn(*a)
        return float(v) if isinstance(v, int) and not isinstance(v, bool) else v


STASH, TAB, CATS, RECIPES = (1400, 500), (1780, 300), (200, 300), (1000, 300)
BAG, KEYS, TITLE, PDA_BODY = (300, 500), (700, 900), (700, 180), (700, 500)
MODES = ["medication", "containers", "food", "mod_weapons"]
PAGES = {"medication": 1, "containers": 3, "food": 1, "mod_weapons": 1}
BOXES = {"other inventory": (1208, 224, 1720, 928), "craft inventory": (480, 88, 1824, 536)}
SHELVES = ["ammo", "medical", "weapons", "food"]
OFF_EN = "Scroll Everything is off. See mod_logs/scroll_everything.log."
OFF_KO = "Scroll Everything이 꺼져 있습니다. mod_logs/scroll_everything.log를 확인하세요."
OFF = {"english": OFF_EN, "german": OFF_EN, "korean": OFF_KO, "corean": OFF_KO,
       "chinese_simplified": "Scroll Everything已关闭。详情见mod_logs/scroll_everything.log。",
       "chinese_traditional": "Scroll Everything 已關閉。詳情請見 mod_logs/scroll_everything.log。"}


class Game:
    def __init__(self, eager=False, missing=(), throw=None, iface_lacks=(), lang="corean"):
        self.missing, self.throw, self.iface_lacks = missing, throw, iface_lacks
        self.lang = lang                    # the language picked in the settings
        self.layers, self.data = [], {}
        self.pointer, self.wheel = (0, 0), 0
        self.left = self.right = False
        self.drag, self.over_mod = None, False
        self.unlocked, self.tabs = 6, 14
        self.shift, self.scale = 0, 1       # a mod that moved the screens, or scaled them
        self.other_wheel = None             # another mod's own wheel, in the step
        self.own_bench = False              # a mod's own workbench on the game's layer
        self.saved = {i: ["item%d" % i] for i in range(14)}
        self.grid = []
        self.stocked = {"ammo", "weapons", "food"}
        self.calls, self.logs, self.notices, self.errors, self.events = [], [], [], [], {}
        self.pda = 0
        self.G = {"Mods_Data": {"Scroll Everything": {"enabled": True, "event_functions": self.events}},
                  "Ui_TraderPage_Selected": 0.0, "mods_api5_ui_state": {"lock_count": 0.0},
                  "__katspeak_get_gml_interface": Method(self.factory)}
        for n in [m for m in dir(self) if m.startswith("g_")]:
            if n[2:] not in missing:
                self.G[n[2:]] = Method(getattr(self, n))
        self.env = (Eager if eager else catspeak.ModEnv)(self.builtins())
        self.env.run_file(SCRIPT)

    # the game's functions
    def g_uiGetData(self): return self.data
    def g___uiGlobal(self): return {"__defaultOnion": {"__inputX": float(self.pointer[0]), "__inputY": float(self.pointer[1])}}

    def el(self, box, **kw):
        l, t, r, b = [float((v + self.shift) * self.scale) for v in box]
        return {"__worldLeft": l, "__worldTop": t, "__worldRight": r, "__worldBottom": b, "__destroyed": False, **kw}

    def g_uiLayerGetRoot(self, layer):
        """The screens as their .ui files build them."""
        if layer not in self.layers:
            return None
        kids = []
        if layer == "inventory layer":
            kids.append(self.el((0, 0, 100, 1080), kitTab=False, index=40.0))   # another mod's toggle button
            kids.append(self.el(BOXES["other inventory"], identifier="other inventory",
                                __children=[self.el((0, 0, 1, 1), kitTab=True, index=99.0)]))
            if self.data.get("stash_page") is not None:
                kids += [self.el((1752, 148 + 56 * i, 1816, 200 + 56 * i), kitTab=True, index=float(i))
                         for i in range(self.tabs)]
            elif self.data.get("trader_target") is not None:
                kids += [self.el((1752, 148 + 56 * i, 1816, 200 + 56 * i), page_index=float(i), alias=a,
                                 kitDim=a != "all" and a not in self.stocked)
                         for i, a in enumerate(["all"] + SHELVES)]
        if layer == "crafting layer" and not self.own_bench:
            kids = [self.el((64, 96 + 72 * i, 424, 168 + 72 * i), identifier="craft cat %d" % i, mode=m)
                    for i, m in enumerate(MODES)]
            kids.append(self.el(BOXES["craft inventory"], identifier="craft inventory"))
        if layer == "pda layer":
            kids = [self.el((296 + 196 * i, 868, 484 + 196 * i, 1000), identifier="pda tab %d" % i) for i in range(6)]
        return {"__children": [{"__children": kids}]}

    def g_uiFindRelaxed(self, root, name, quiet=False):
        assert quiet
        for e in root["__children"][0]["__children"]:
            if e.get("identifier") == name:
                return e
        return None

    def g_ux_layer_live(self, name): return bool(self.layers) and self.layers[-1] == name
    def g_mods_api5_ui_mouse_over(self): return self.over_mod
    def g_ux_ui_sound(self, s): self.calls.append(("sound", s))

    def g_ui_stash_populate(self, i):
        if self.throw == "stash":
            raise catspeak.CatspeakError("boom")
        assert i == int(i) and i in self.saved
        if self.data.get("stash_page") is not None:      # ui_stash_close: what is on the screen is saved
            self.saved[int(self.data["stash_page"])] = [x for x in self.grid if x != self.drag]
        self.data["stash_page"] = float(i)
        self.grid = list(self.saved[int(i)])

    def g_ux_bench_pages(self): return self.data.get("crafting_pages", 1)

    def g_ux_bench_open_mode(self, m):
        self.data.update(crafting_mode=m, crafting_page=0.0, crafting_pages=float(PAGES[m]))

    def g_ux_bench_turn_page(self, d):
        to = self.data["crafting_page"] + d
        if to < 0 or to >= self.data["crafting_pages"]:
            return 0
        self.data["crafting_page"] = to
        return 1

    def g_ui_trader_is_open(self): return self.data.get("trader_target") is not None

    def g_ui_trader_populate(self, who, alias):
        self.data["trader_page"] = alias
        self.calls.append(("shelf", who, alias))

    def g_pda_input_live(self): return self.g_ux_layer_live("pda layer")

    def g_pda_tab_step(self, d):
        self.pda = (self.pda + int(d)) % 7
        self.G["pda_tab_ix"] = float(self.pda)
        return 1

    def factory(self):
        assert "is_vec3" in self.G and "is_vec4" in self.G
        api = {"variable_global_get": self.G.get, "variable_global_set": self.G.__setitem__,
               "asset_get_index": lambda n: -1, "method": lambda s, i: None,
               "is_method": lambda v: isinstance(v, Method),
               "mouse_wheel_up": lambda: self.wheel < 0, "mouse_wheel_down": lambda: self.wheel > 0}
        return catspeak.CatStruct({k: Method(v) for k, v in api.items() if k not in self.iface_lacks})

    def builtins(self):
        s = lambda o: self.G if o == -5 else o
        text = lambda v: str(int(v)) if isinstance(v, float) and v == int(v) else str(v)
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
        return {
            "ModLog": lambda e, t: self.logs.append(t), "CoopNotice": lambda e, t, n: self.notices.append(t),
            "EventAssignFunction": lambda e, n, f: self.events.__setitem__(n, f),
            "StructExists": lambda e, o, k: k in s(o), "StructGet": lambda e, o, k: o.get(k),
            "StructSet": lambda e, o, k, v: s(o).__setitem__(k, v),
            "StructRemove": lambda e, o, k: s(o).pop(k, None), "StructGetNames": lambda e, o: list(o),
            "ScriptGet": lambda e, n: self.G.get(n), "IsStruct": lambda e, v: isinstance(v, dict),
            "IsArray": lambda e, v: isinstance(v, list), "IsNumber": lambda e, v: num(v),
            "ArrayLength": lambda e, a: float(len(a)), "String": lambda e, v: text(v),
            "LanguageGetCurrent": lambda e: self.lang,
            "ArrayPush": lambda e, a, v: a.append(v), "Max": lambda e, a, b: max(a, b),
            "MouseCheckButton": lambda e, b: self.left if b == 1 else self.right, "mb_left": 1.0, "mb_right": 2.0,
            "ItemDragGet": lambda e: {"loot": self.drag} if self.drag else None,
            "StashIsOpen": lambda e: self.layers[:1] == ["inventory layer"] and self.data.get("stash_page") is not None,
            "Min": lambda e, a, b: min(a, b),
            "StashPageCount": lambda e: float(self.unlocked),
        }

    def fire(self, name):
        try:
            self.env.call(self.events[name])
        except (catspeak.CatspeakError, AssertionError) as e:
            self.errors.append(str(e))

    def frame(self, wheel=0, at=None):
        self.pointer = at or self.pointer
        self.wheel = wheel
        if wheel and self.g_ux_layer_live("crafting layer") and self.data["crafting_pages"] > 1:
            x, y = self.pointer
            if 480 <= x <= 1824 and 88 <= y <= 536:
                self.g_ux_bench_turn_page(1 if wheel > 0 else -1)
        if wheel and self.other_wheel:
            self.other_wheel()
        self.fire("draw_gui")
        self.wheel = 0

    def scroll(self, at, *notches):       # a frame between the notches
        for n in notches:
            self.frame(n, at)
            self.frame()


class Base:
    eager = False

    def game(self, **kw):
        g = Game(self.eager, **kw)
        g.fire("enter_hub")
        return g

    def stash(self, **kw):
        g = self.game(**kw)
        g.layers, g.data["stash_page"], g.grid = ["inventory layer"], 0.0, list(g.saved[0])
        g.frame()
        return g

    def bench(self, mode="medication"):
        g = self.game()
        g.layers = ["crafting layer"]
        g.g_ux_bench_open_mode(mode)
        g.frame()
        return g

    def trader(self):
        g = self.game()
        g.layers, g.data["trader_target"], g.data["trader_page"] = ["inventory layer"], "barman", "all"
        g.frame()
        return g

    def at(self, g): return g.data["crafting_mode"], int(g.data["crafting_page"])

    def test_stash_pages_stop_at_both_ends_and_keep_every_item(self):
        g = self.stash()
        before = {k: list(v) for k, v in g.saved.items()}
        g.scroll(STASH, -1)
        self.assertEqual(g.data["stash_page"], 0)
        g.scroll(STASH, 1, 1)
        self.assertEqual(g.data["stash_page"], 2)
        g.scroll(TAB, *[1] * 20)
        self.assertEqual(g.data["stash_page"], 5)
        g.scroll(TAB, *[-1] * 20)
        self.assertEqual((g.data["stash_page"], g.saved, g.errors), (0, before, []))

    def test_the_stash_goes_as_far_as_the_tabs_on_the_screen(self):
        for tabs, last in ((14, 13), (18, 17), (0, 13)):    # the game's, a mod's extra pages, no tabs found
            g = self.stash()
            g.saved = {i: ["item%d" % i] for i in range(20)}
            g.unlocked, g.tabs = 20, tabs
            g.scroll(STASH, *[1] * 25)
            self.assertEqual((g.data["stash_page"], g.errors), (last, []))

    def test_moved_or_scaled_screens_are_followed(self):
        for shift, scale in ((-150, 1), (0, 2)):
            at = lambda p: tuple((v + shift) * scale for v in p)
            g = self.stash()
            g.shift, g.scale = shift, scale
            g.scroll(at(TAB), 1)
            g.scroll(at(STASH), 1)
            g.scroll(at(BAG), 1)
            self.assertEqual((g.data["stash_page"], g.errors), (2, []))

    def test_another_mods_workbench_is_left_alone(self):
        g = self.bench()
        g.own_bench = True
        g.scroll(CATS, 1)
        g.scroll(RECIPES, 1)
        self.assertEqual((self.at(g), g.errors), (("medication", 0), []))

    def test_a_page_another_mod_turned_this_frame_is_not_turned_again(self):
        g = self.stash()
        g.other_wheel = lambda: g.g_ui_stash_populate(g.data["stash_page"] + 1)
        g.scroll(STASH, 1, 1)
        self.assertEqual((g.data["stash_page"], g.errors), (2, []))

    def test_a_missing_stash_function_switches_off_only_the_stash(self):
        g = self.stash(missing=("ui_stash_populate",))
        g.scroll(STASH, 1)
        self.assertEqual((g.data["stash_page"], g.errors), (0, []))
        g.layers = ["pda layer"]
        g.frame()
        g.scroll(KEYS, 1)
        self.assertEqual((g.pda, g.errors, g.notices), (1, [], []))

    def test_a_missing_function_switches_off_only_its_screen(self):
        g = self.stash(missing=("ux_bench_open_mode", "ui_trader_populate", "ux_ui_sound"))
        g.scroll(STASH, 1)
        self.assertEqual((g.data["stash_page"], g.notices), (1, []))
        g.layers = ["crafting layer"]
        g.data.update(crafting_mode="medication", crafting_page=0.0, crafting_pages=1.0)
        g.frame()
        g.scroll(CATS, 1)
        self.assertEqual((self.at(g), g.errors), (("medication", 0), []))

    def test_stash_is_left_alone_in_every_unsafe_state(self):
        for name, value in (("left", True), ("right", True), ("drag", "item0"), ("over_mod", True),
                            ("layers", ["inventory layer", "sort menu"])):
            g = self.stash()
            setattr(g, name, value)
            g.scroll(STASH, 1)
            self.assertEqual((g.data["stash_page"], g.grid), (0, ["item0"]), name)
        g = self.stash()
        g.G["mods_api5_ui_state"]["lock_count"] = 1.0
        g.scroll(STASH, 1)
        self.assertEqual(g.data["stash_page"], 0)
        g = self.stash()
        g.scroll(BAG, 1)
        self.assertEqual(g.data["stash_page"], 0)

    def test_a_closed_screen_or_a_plain_container_ignores_the_wheel(self):
        g = self.stash()
        g.layers = []
        g.scroll(STASH, 1)
        g.layers, g.data["stash_page"] = ["inventory layer"], None
        g.scroll(STASH, 1)
        self.assertEqual((g.data["stash_page"], g.calls, g.errors), (None, [], []))

    def test_categories(self):
        g = self.bench()
        g.scroll(CATS, -1)
        self.assertEqual(self.at(g), ("medication", 0))
        g.scroll(CATS, 1, 1)
        self.assertEqual(self.at(g), ("food", 0))
        g.scroll(CATS, 1, 1, 1)
        self.assertEqual(self.at(g), ("mod_weapons", 0))
        self.assertEqual(g.errors, [])

    def test_recipes_run_through_every_page_once_down_and_up(self):
        path = [("containers", 0), ("containers", 1), ("containers", 2), ("food", 0), ("mod_weapons", 0)]
        for idle in (True, False):       # with and without frames between the notches
            g, seen = self.bench(), []
            for d in [1] * 5 + [-1] * 5:
                g.frame(d, RECIPES)
                if idle:
                    g.frame()
                seen.append(self.at(g))
            self.assertEqual(seen[:5], path)
            self.assertEqual(seen[5:], [path[2 + 1], path[2], path[1], path[0], ("medication", 0)])
            self.assertEqual(g.errors, [])

    def test_trader_tabs_skip_empty_shelves_and_light_the_right_tab(self):
        g = self.trader()
        g.scroll(TAB, 1, 1, 1, 1, 1)
        shelves = [c[2] for c in g.calls if c[0] == "shelf"]
        self.assertEqual((shelves, g.G["Ui_TraderPage_Selected"]), (["ammo", "weapons", "food"], 4))
        g.scroll(TAB, -1, -1, -1, -1)
        self.assertEqual([c[2] for c in g.calls if c[0] == "shelf"][3:], ["weapons", "ammo", "all"])
        self.assertEqual((g.G["Ui_TraderPage_Selected"], g.errors), (0, []))

    def test_trader_shelf_itself_is_the_games(self):
        g = self.trader()
        g.scroll(STASH, 1)
        g.scroll((1780, 148 + 56 * 5), 1)            # under the last tab
        self.assertEqual(g.calls, [])

    def test_pda_only_on_its_keys_and_title(self):
        g = self.game()
        g.layers = ["pda layer"]
        g.frame()
        g.scroll(PDA_BODY, 1)
        self.assertEqual(g.pda, 0)
        g.scroll(KEYS, 1, 1)
        g.scroll(TITLE, -1)
        self.assertEqual((g.pda, g.errors), (1, []))

    def test_a_missing_function_turns_it_off_and_says_so_once(self):
        for kw in ({"missing": ("uiGetData",)}, {"iface_lacks": ("mouse_wheel_up",)}):
            g = self.stash(**kw)
            g.fire("enter_raid")
            g.scroll(STASH, 1)
            self.assertEqual((len(g.notices), g.data["stash_page"], g.errors), (1, 0, []))
            self.assertTrue(any("off:" in x for x in g.logs))

    def test_the_off_notice_is_in_the_players_language(self):
        for lang, text in OFF.items():
            g = self.stash(missing=("uiGetData",), lang=lang)
            self.assertEqual((g.notices, g.errors), ([text], []), lang)
            self.assertTrue(all(line.isascii() for line in g.logs), g.logs)       # the log stays English

    def test_errors_do_not_repeat_forever(self):
        g = self.stash(throw="stash")
        g.scroll(STASH, *[1] * 10)
        self.assertEqual(len(g.errors), 3)
        self.assertTrue(any("too many errors" in x for x in g.logs))

    def test_quiet_before_the_save_is_loaded(self):
        g = Game(self.eager)
        g.scroll(STASH, 1)
        self.assertEqual((g.calls, g.errors), ([], []))


class Lazy(Base, unittest.TestCase):
    pass


class EagerLogic(Base, unittest.TestCase):
    eager = True


if __name__ == "__main__":
    unittest.main()
