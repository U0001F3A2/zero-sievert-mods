"""A model of the trade screen, after the game's bytecode (VM/data.win 1.5.2).

  * The save is one file: pre_raid/Inventory/items, chest/chest_N/items and the mods' FileData. db_close writes
    it when something changed (db_close @40-236); FileDataWrite and FileDataDelete do too. `disk` keeps every
    state ever written, so a test can "kill" the game at each of them.
  * While the inventory is open the items are UI elements: (parent, loot). The loot struct is the item itself;
    ui_convert_element_to_loot only rewrites its x and y. LootTake destroys the element and leaves the loot.
  * inventory_write_to_db (@144-544): every element whose parent isn't "other inventory" goes to the bag's
    record, the two trade tables included.
  * ui_trader_do_deal: inventory_write_to_db first (@580); then the space check, which can refuse the deal
    without any event (@800-832); then bought goods move to the grid, everything outside sell/buy/other is
    saved as the bag (@2012-2520), the tables are cleared (@2768-2832), trade_completed fires (@3024).
  * ui_inventory_close_all: ui_trading_close first moves what lies on the sell table to the grid (@280-324) and
    gives bought goods back; then all but "other inventory" is saved as the bag (@328-764).
  * InventoryAdd and StashSetPage are not modelled: the mod must not use them. An unknown call fails.
"""
import json
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import catspeak  # noqa: E402

GRID = "player inventory"
CLASS = {"asset": 101.0, "script": 102.0}
GEAR = ["weapon slot 1", "weapon slot 2", "armor slot", "backpack slot", "headset slot"] + \
    ["quick slot %d" % i for i in range(1, 7)]


class Row(dict):
    """A struct: compared by identity, as GML does."""
    __hash__ = None

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other


class Rows(list):
    """An array: compared by identity."""
    __hash__ = None

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other


def deep(v):
    if isinstance(v, dict):
        return Row({k: deep(x) for k, x in v.items()})
    if isinstance(v, list):
        return Rows(deep(x) for x in v)
    return v


def plain(v):
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def item(name, quantity=1, slot=0, placement=GRID, **kw):
    return Row(dict(item=name, quantity=float(quantity), durability=100.0, x=slot % 8 * 16.0, y=slot // 8 * 16.0,
                    rotation=0.0, placement=placement, seen=True, created_from_player=False), **kw)


class GmlError(Exception):
    pass


class Killed(BaseException):
    pass


class Method:
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, env, *a):
        return self.fn(*a)


class Game:
    def __init__(self, bag=(), tabs=((),), data=None, classes=("asset",), missing=(), rival=False, bridge=True, lang="english"):
        self.save = Row(bag=Rows(deep(r) for r in bag), data=deep(data or {}))
        for i, tab in enumerate(tabs):
            self.save["chest_%d" % i] = Rows(deep(r) for r in tab)
        for i, tab in enumerate(tabs):
            for r in self.save["chest_%d" % i]:
                r["placement"] = "other inventory"
        self.pages = len(tabs)
        self.classes, self.missing = set(classes), set(missing)
        self.disk, self.changed, self.db = [], False, None
        self.ui, self.open, self.stash_open, self.trading, self.drag = [], False, False, False, None
        self.hub = self.player = True
        self.mouse, self.click = (960, 540), False
        self.logs, self.notices, self.errors, self.buttons, self.events = [], [], [], [], {}
        self.kill_at = None                       # raise Killed at the n-th write to the disk
        self.fail = {}                            # function name -> call number that throws
        self.calls = Counter()
        self.space, self.popup, self.actions, self.target = True, False, set(), "pre_raid"
        self.lang = lang
        self.G = {"Mods_Data": {"Trade From Stash": {"enabled": True, "event_functions": self.events}},
                  "__Mods_Context_Current": None}
        if rival:
            self.G["Mods_Data"]["Sell from Stash"] = {"enabled": True, "event_functions": {}}
        if bridge:
            self.G["__katspeak_get_gml_interface"] = lambda env: self.interface()
        for name in ("db_open", "db_write", "db_close", "db_read_ext", "inventory_target_db", "inventory_write_to_db",
                     "ui_convert_loot_to_element", "uiLayerGetRoot", "uiFind", "ui_trader_is_open", "SnapDeepCopy",
                     "ui_inventory_check_weight", "ui_inventory_close_all", "stash_try_store", "ux_layer_live",
                     "player_init_load_items"):
            if name not in self.missing:
                self.G[name] = Method(self.counted(name, getattr(self, name)))
        self.G["class_ui_item"] = Method(lambda *a: None)
        self.env = catspeak.ModEnv(self.api())
        self.player_init_load_items()
        self.env.run_file(ROOT / "mod" / "init.script")
        self.fire("enter_hub")

    # -- running ---------------------------------------------------------------------------------
    def counted(self, name, fn):
        def call(*a):
            self.calls[name] += 1
            if self.fail.get(name) == self.calls[name]:
                raise GmlError(name + " failed")
            return fn(*a)
        return call

    def fire(self, event, *a):
        fn = self.events.get(event)
        if fn is None:
            return
        before, self.G["__Mods_Context_Current"] = self.G["__Mods_Context_Current"], self.G["Mods_Data"]["Trade From Stash"]
        try:
            self.env.call(fn, *a)
        except (GmlError, catspeak.CatspeakError) as e:
            self.errors.append("%s: %s" % (event, e))
        finally:
            self.G["__Mods_Context_Current"] = before

    def draw(self, n=1):
        for _ in range(n):
            self.buttons = []
            self.fire("draw_gui")
            self.click = False

    # -- the save --------------------------------------------------------------------------------
    def flush(self):
        self.disk.append(json.dumps(plain(self.save)))
        if self.kill_at is not None and len(self.disk) >= self.kill_at:
            raise Killed()

    def key(self, db, section):
        if (db, section) == ("pre_raid", "Inventory"):
            return "bag"
        if (db, section) == ("raid", "Inventory"):
            return "raid"
        assert db == "chest" and section in self.save, (db, section)
        return section

    def db_open(self, db):
        if self.db is not None:
            raise GmlError("db_open while another is open")
        self.db = db

    def db_write(self, section, key, value):
        assert key == "items" and isinstance(value, list)
        k = self.key(self.db, section)
        json.dumps(plain(value))
        if self.save[k] is not value:
            self.save[k] = value if isinstance(value, Rows) else Rows(value)
            self.changed = True

    def db_close(self):
        self.db = None
        if self.changed:
            self.changed = False
            self.flush()

    def db_read_ext(self, db, section, key, default):
        k = self.key(db, section)
        if not isinstance(self.save[k], Rows):
            self.save[k] = Rows(self.save[k])
        return self.save[k]

    def inventory_target_db(self):
        return self.target

    def SnapDeepCopy(self, v):
        return deep(v)

    # -- the screen ------------------------------------------------------------------------------
    def put(self, loot, where):
        self.ui.append([where, loot])

    def on(self, where):
        return [l for w, l in self.ui if w == where]

    def uiLayerGetRoot(self, name):
        assert name == "inventory layer" and self.open
        return Row(root=True)

    def uiFind(self, root, name):
        assert root.get("root")
        if name in ("sell inventory", "buy inventory") and not self.trading:
            return None
        return Row({"identifier": name, "__children": Rows(self.on(name))})

    def ui_convert_loot_to_element(self, loot, cls, where, root):
        assert self.open and root.get("root") and where == GRID
        if loot["quantity"] <= 0:
            return None                          # @128-172
        if cls not in [CLASS.get(c) for c in self.classes] and not (isinstance(cls, Method) and "global" in self.classes):
            if "silent" in self.classes:
                return None                      # nothing comes of it
            raise GmlError("not a constructor")
        for w, l in self.ui:
            assert l is not loot, "on the screen twice"
        assert loot["placement"] == where
        self.put(loot, where)

    def ui_trader_is_open(self):
        return self.trading

    def ui_inventory_check_weight(self):
        return None

    def LootTake(self, loot):
        for i, (w, l) in enumerate(self.ui):
            if l is loot:
                assert w == GRID or w.startswith("quick"), w
                del self.ui[i]
                return True
        return False

    def InventoryGetItems(self):
        if self.open:
            return Rows(l for w, l in self.ui if w == GRID or w.startswith("quick"))
        return Rows(l for l in self.save["bag"] if l["placement"] == GRID or l["placement"].startswith("quick"))

    def inventory_write_to_db(self):
        self.db_open("pre_raid")
        self.db_write("Inventory", "items", Rows(l for w, l in self.ui if w != "other inventory"))
        self.db_close()

    # -- the player ------------------------------------------------------------------------------
    def trade(self):
        self.draw()
        self.open = self.trading = True
        self.ui = []
        for r in self.save["bag"]:
            self.put(deep(r), r["placement"])
        self.put(item("trader_gun", 1, placement="other inventory"), "other inventory")
        self.draw(2)

    def press(self, n):
        """Click the column's n-th button: 0 the bag, 1.. the tabs."""
        self.mouse, self.click = (76, 160 + 50 * n + 20), True
        self.draw()
        self.mouse = (960, 540)
        self.draw()

    def move(self, loot, where):
        for e in self.ui:
            if e[1] is loot:
                e[0] = where
                loot["placement"] = where
                return
        raise AssertionError("not on the screen")

    def find(self, name, where=GRID):
        return next(l for l in self.on(where) if l["item"] == name)

    # 1x1 items: goods, split stacks and what comes back take the first free cell
    def room(self, rows):
        taken = {(int(r["x"] // 16), int(r["y"] // 16)) for r in rows if r["quantity"] > 0}
        return next(((x * 16.0, y * 16.0) for y in range(11) for x in range(8) if (x, y) not in taken), None)

    def seat(self, loot):
        at = self.room(self.on(GRID))
        if at is None:
            return False
        loot["x"], loot["y"] = at
        return True

    def deal(self, sell=(), buy=(), space=True):
        for loot in sell:
            self.move(loot, "sell inventory")
            loot["x"], loot["y"] = 0.0, 0.0
        for loot in buy:
            loot["placement"] = "buy inventory"
            self.put(loot, "buy inventory")
        self.draw()
        self.inventory_write_to_db()
        if not space:
            return False
        for e in self.ui:
            if e[0] == "buy inventory":
                assert self.seat(e[1])
                e[0] = e[1]["placement"] = GRID
        self.db_open("pre_raid")
        self.db_write("Inventory", "items",
                      Rows(l for w, l in self.ui if w not in ("sell inventory", "buy inventory", "other inventory")))
        self.db_close()
        self.ui = [e for e in self.ui if e[0] not in ("sell inventory", "buy inventory")]
        self.fire("trade_completed")
        self.draw()
        return True

    def split(self, loot, n):
        new = deep(loot)
        assert self.seat(new)
        new["quantity"] = float(n)
        loot["quantity"] -= n
        self.put(new, GRID)
        return new

    def stash_try_store(self, loot):
        for p in range(self.pages):
            rows = self.db_read_ext("chest", "chest_%d" % p, "items", [])
            at = self.room(rows)
            if at is None:
                continue
            loot["x"], loot["y"] = at
            loot["placement"] = "other inventory"
            rows.append(loot)                    # the same array: db_write sees no change (@592-676)
            return True
        return False

    def ux_layer_live(self, name):
        return self.open and not self.popup and name == "inventory layer"

    def ui_inventory_close_all(self):
        for e in list(self.ui):                  # ui_trading_close
            if e[0] == "sell inventory":
                if self.seat(e[1]):
                    e[0] = e[1]["placement"] = GRID
                elif self.stash_try_store(deep(e[1])):
                    self.ui.remove(e)
            if e[0] == "buy inventory":
                self.ui.remove(e)
        self.inventory_write_to_db()
        self.player_init_load_items()
        self.open = self.trading = False
        self.ui = []

    def player_init_load_items(self):
        # player_loadout_update @244-432: the gear in use is the saved rows themselves
        bag = self.save["raid" if self.target == "raid" else "bag"]
        self.loadout = {r["placement"]: r for r in bag if r["placement"] in GEAR}

    def linked(self):
        bag = self.save["raid" if self.target == "raid" else "bag"]
        gear = [r for r in bag if r["placement"] in GEAR]
        return len(gear) == len(self.loadout) and all(self.loadout.get(r["placement"]) is r for r in gear)

    def close(self, frames=3):
        if self.open:
            self.ui_inventory_close_all()
        self.draw(frames)

    def menu(self, loot, action):
        """The context menu. A mod's row of the same name runs instead of the game's action."""
        if (action, "category:container") in self.actions and "container_amount" in loot:
            self.fire("item_action", loot, action)
            return False
        if action == "Collect":                  # loot_action_container_collect: the screen, then every saved tab
            kind = loot["holds"]
            for e in list(self.ui):
                if e[1]["item"] == kind:
                    loot["container_amount"] += e[1]["quantity"]
                    e[1]["quantity"] = 0.0
                    self.ui.remove(e)
            for p in range(self.pages):
                for r in self.save["chest_%d" % p]:
                    if r["item"] == kind:
                        loot["container_amount"] += r["quantity"]
                        r["quantity"] = 0.0
        if action == "Use" and "container_amount" in loot:
            self.inventory_write_to_db()         # loot_action_use_now @4, then the stack on the screen only (@836)
            new = item(loot["holds"], 10)
            assert self.seat(new)
            self.put(new, GRID)
            loot["container_amount"] -= 10.0
            return True
        if action in ("Use", "Scrap"):           # both save the screen first, then the item is gone
            self.inventory_write_to_db()
            loot["quantity"] = 0.0
            self.ui = [e for e in self.ui if e[1] is not loot]
            if action == "Scrap":
                n = item("scrap", 1)
                assert self.seat(n)
                self.put(n, GRID)
        return True

    # -- the state -------------------------------------------------------------------------------
    def state(self):
        return state(plain(self.save))

    def reload(self, text=None, **kw):
        s = json.loads(text if text is not None else self.disk[-1])
        g = Game(s["bag"], [s["chest_%d" % i] for i in range(self.pages)], s["data"], **kw)
        g.draw(3)
        return g

    # -- the mod API -----------------------------------------------------------------------------
    def interface(self):
        assert "is_vec3" in self.G and "is_vec4" in self.G
        index = {"class_ui_item": CLASS["asset"], "gml_Script_class_ui_item": CLASS["script"]}
        def asset(env, n):
            return index[n] if n in index and n not in self.missing else -1
        def glob(env, n):
            return self.G.get(n)
        return {"variable_global_get": glob, "asset_get_index": asset, "method": lambda env, s, i: None,
                "is_method": lambda env, v: isinstance(v, Method)}

    def file_write(self, k, v):
        self.save["data"][k] = deep(v)
        self.flush()

    def file_delete(self, k):
        if self.save["data"].pop(k, None) is not None:
            self.flush()
            return True
        return False

    def api(self):
        def ctx(n):
            c = self.G["__Mods_Context_Current"]
            return self.G.get(n) if isinstance(c, dict) and c.get("scripts") == -5 else None
        g = lambda o: self.G if isinstance(o, (int, float)) and o == -5 else o
        funcs = {
            "ModLog": self.logs.append, "CoopNotice": lambda t, s: self.notices.append(t),
            "LanguageGetCurrent": lambda: self.lang, "EventAssignFunction": self.events.__setitem__,
            "GameIsInHub": lambda: self.hub, "PlayerExists": lambda: self.player,
            "InventoryIsOpen": lambda: self.open, "StashIsOpen": lambda: self.open and self.stash_open,
            "InventoryGetItems": self.InventoryGetItems, "LootTake": self.counted("LootTake", self.LootTake),
            "ItemDragGet": lambda: self.drag, "StashPageCount": lambda: self.pages,
            "StashGetPage": lambda p: Rows(deep(r) for r in self.save["chest_%d" % int(p)] if r["quantity"] > 0),
            "FileDataWrite": self.file_write, "FileDataDelete": self.file_delete,
            "FileDataRead": lambda k: deep(self.save["data"].get(k)),
            "MouseGuiX": lambda: self.mouse[0], "MouseGuiY": lambda: self.mouse[1],
            "MouseCheckButtonPressed": lambda b: self.click, "MouseOverModUi": lambda v: True,
            "DrawRectangle": lambda *a: True, "DrawText": lambda x, y, t, *a: self.buttons.append(t),
            "ScriptGet": ctx, "Irandom": lambda n: 7,
            "ItemActionAdd": lambda a, m: self.actions.add((a, m)),
            "ItemActionRemove": lambda a, m: self.actions.discard((a, m)),
            "IsArray": lambda a: isinstance(a, list), "IsStruct": lambda a: isinstance(a, dict),
            "IsNumber": lambda a: type(a) in (int, float), "IsString": lambda a: isinstance(a, str),
            "ArrayPush": list.append, "ArrayLength": len, "ArrayContains": lambda a, k: any(x == k for x in a),
            "ArrayDelete": lambda a, i, n: a.__delitem__(slice(int(i), int(i + n))),
            "StructGet": lambda o, k: dict.get(g(o), k), "StructSet": lambda o, k, v: g(o).__setitem__(k, v),
            "StructExists": lambda o, k: k in g(o), "StructRemove": lambda o, k: g(o).pop(k, None),
            "StructGetNames": lambda o: list(o),
            "String": lambda v: str(int(v)) if isinstance(v, float) and v.is_integer() else str(v),
        }
        def wrap(fn):
            return lambda env, *a: fn(*a)
        return {"mb_left": 1, "fa_center": 1, "fa_middle": 1, **{k: wrap(v) for k, v in funcs.items()}}


def clean(row):
    return json.dumps({k: v for k, v in row.items() if k not in ("x", "y", "placement", "trade_from_stash_tab", "trade_from_stash_home")}, sort_keys=True)


def state(s):
    """What the player owns: gear by slot, bag, tabs. Each item with all its fields."""
    out = {"gear": sorted((r["placement"], clean(r)) for r in s["bag"] if r["placement"] in GEAR),
           "bag": sorted(clean(r) for r in s["bag"] if r["placement"] not in GEAR)}
    for k in s:
        if k.startswith("chest_"):
            out[k] = sorted(clean(r) for r in s[k])
    return out


def everything(s):
    c = Counter()
    for k, rows in s.items():
        if k == "bag" or k.startswith("chest_"):
            c.update(clean(r) for r in rows if r["quantity"] > 0)
    return c
