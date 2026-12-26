"""Small API 5 host. The actual transfer code runs in the mod's Catspeak script."""
import sys
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import catspeak


def cell(v):
    # The game's own rounding, in StashSetPage and class_loot_grid.
    return int((v + 1) // 16)


class Loot(dict):
    """A class_loot instance. JsonStringify refuses these. Equal if in the same cell."""
    def __eq__(self, other):
        def key(d):
            return {k: cell(v) if k in ("x", "y") else v for k, v in d.items()}
        return isinstance(other, dict) and key(self) == key(other)

    __hash__ = None


def loot(item, qty, slot=0, **kwargs):
    # The inventory screen saves positions half a pixel off the 16-pixel grid.
    return Loot(dict(item=item, quantity=qty, durability=100, rotation=0,
                     x=slot % 8 * 16 + 0.5, y=slot // 8 * 16 + 0.5, placement="other inventory",
                     seen=True, created_from_player=False), **kwargs)


def plain(value):
    # SnapDeepCopy: constructor instances come back as plain structs.
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    return [plain(v) for v in value] if isinstance(value, list) else value


def stringify(value):
    def bad(v):
        if isinstance(v, dict):
            return type(v) is not dict or any(map(bad, v.values()))
        return isinstance(v, list) and any(map(bad, v))
    return "" if bad(value) else json.dumps(value, ensure_ascii=False)


def bag(item, qty, slot=0, **kwargs):
    return loot(item, qty, slot, placement="player inventory", **kwargs)


def cells(item, size):
    x, y = cell(item["x"]), cell(item["y"])
    w, h = size if not item["rotation"] else size[::-1]
    return {(x + c, y + r) for c in range(w) for r in range(h)}


def layout(items, sizes):
    occupied = set()
    for item in items:
        block = cells(item, sizes.get(item["item"], (1, 1)))
        if any(x < 0 or y < 0 or x >= 8 or y >= 11 for x, y in block) or block & occupied:
            raise AssertionError(f"Invalid layout at {item!r}")
        occupied |= block
    return occupied


HOLDS = {"case": "a", "bbox": "b"}      # container id -> the item it holds


def quantity(items, name):
    return sum((i["quantity"] if i["item"] == name else 0)
               + (i.get("container_amount", 0) if HOLDS.get(i["item"]) == name else 0)
               for i in items)


class Method:
    """A GML function value, as the interface's is_method knows it."""
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, env, *args):
        return self.fn(*args)


class Game:
    """Only local calls exist. Unmocked APIs (including networking) fail immediately."""

    def __init__(self, inventory, pages, version=5, bridge=True, missing=(), lang="english"):
        self.bag, self.pages = inventory, pages
        self.limits = {"gun": 1, "case": 1, "bbox": 1, "vest": 1}
        self.categories = {"gun": "weapon", "case": "container", "bbox": "container"}
        self.sizes, self.guns, self.needs, self.data, self.events = {}, {}, {}, {}, {}
        self.unknown, self.quest = set(), set()
        self.hub, self.player, self.open = True, True, False
        self.lang = lang
        self.pressed = self.down = False
        self.notices, self.logs, self.writes, self.removes, self.adds = [], [], [], [], []
        self.reject_writes, self.reject_removes = set(), set()
        self.reads = self.bag_reads = 0
        self.reject_adds = False
        self.after_write = self.after_remove = None
        self.actions, self.sprites = [], {}
        self.live_writes, self.saves, self.reject_live = [], [], False
        # The game's globals, as mods reach them through StructGet(-5) and ScriptGet.
        self.G = {"Mods_Data": {"Quick Stack": {"enabled": True, "event_functions": self.events}},
                  "__Mods_Context_Current": None}
        if bridge:
            self.G["__katspeak_get_gml_interface"] = lambda env: self.interface()
            for name in ("item_container_get_item_id", "db_read_ext", "db_force_save_soft"):
                if name not in missing:
                    self.G[name] = Method(getattr(self, name))
        self.env = catspeak.ModEnv(self.api(version))
        self.env.run_file(ROOT / "mod" / "init.script")
        if version >= 5:
            self.events["enter_hub"]()
            for _ in range(3):
                self.draw()

    def draw(self, pressed=False, down=False):
        self.pressed, self.down = pressed, down
        self.events["draw_gui"]()
        return self.env.steps

    def press(self):
        """Press F10 and play every frame of the transfer. Returns the busiest frame's steps."""
        steps = [self.draw(True, True)]
        self.frames = 1
        while True:
            steps.append(self.draw())
            if self.env.globals.get("qk_job") is None:
                return max(steps)
            self.frames += 1

    def totals(self):
        result = Counter()
        for i in self.bag + sum(self.pages, []) + list(self.data.values()):
            result[i["item"], i["durability"]] += i["quantity"]
            if i.get("container_amount"):
                result[HOLDS[i["item"]], 100] += i["container_amount"]
        return result

    def interface(self):
        assert "is_vec3" in self.G and "is_vec4" in self.G
        return {"variable_global_get": lambda env, n: self.G.get(n), "asset_get_index": lambda env, n: -1,
                "method": lambda env, s, i: None, "is_method": lambda env, v: isinstance(v, Method)}

    def item_container_get_item_id(self, name):
        return HOLDS[name]

    def db_read_ext(self, db, section, key, default):
        # The stored array itself, not a copy (db_read_ext @480-504).
        assert (db, key) == ("chest", "items"), (db, key)
        assert self.hub and not self.open
        num = int(section.removeprefix("chest_"))
        if self.reject_live:
            return default
        self.live_writes.append(num)
        return self.pages[num] if num < len(self.pages) else default

    def db_force_save_soft(self, db):
        assert db == "chest"
        self.saves.append(db)
        tab = self.pages[self.live_writes[-1]]
        tab[:] = [row if isinstance(row, Loot) else Loot(row) for row in tab]
        if self.after_write:
            self.after_write(self, self.live_writes[-1])

    def read(self, num):
        self.reads += 1
        # Emptied rows stay in the stored array for a while; the page copy leaves them out (@27652).
        return plain([row for row in self.pages[int(num)] if row["quantity"] > 0])

    def inventory(self):
        self.bag_reads += 1
        return list(self.bag)  # the live structs, not copies

    def limit(self, name):
        return self.limits.get(name, 10)

    def set_page(self, num, rows):
        num = int(num)
        self.writes.append(num)
        if self.open or len(self.writes) in self.reject_writes or len(rows) > 88:
            return False
        # Stricter than the game. No fallback to the first free spot if our
        # script accidentally moves/overlaps an existing item.
        layout(rows, self.sizes)
        new = []
        for src in rows:
            name = src["item"]
            if name in self.unknown:
                return False
            item = loot(name, max(1, min(self.limit(name), int(src["quantity"]))),
                        x=cell(src["x"]) * 16, y=cell(src["y"]) * 16, rotation=src["rotation"],
                        durability=max(0, min(src["durability"], 100)))
            if "mod_data" in src:
                item["mod_data"] = deepcopy(src["mod_data"])
            if name in HOLDS:
                # __mods5_it_loot_build @8304-8484: cut to one stack of the held item!
                item["container_amount"] = max(0, min(self.limit(HOLDS[name]), int(src.get("container_amount", 0))))
            new.append(item)
        self.pages[num] = new
        if self.after_write:
            self.after_write(self, num)
        return True

    def remove(self, target):
        self.removes.append(target)
        if len(self.removes) in self.reject_removes:
            return False
        for index, entry in enumerate(self.bag):
            if all(target[k] == entry[k] for k in ("item", "placement", "x", "y")):
                self.bag.pop(index)
                if self.after_remove:
                    self.after_remove(self)
                return True
        return False

    def add(self, target):
        self.adds.append(deepcopy(target))
        if self.reject_adds:
            return False
        taken = layout([i for i in self.bag if i["placement"] == "player inventory"], self.sizes)
        name = target["item"]
        for turn in (0, 90):
            for slot in range(88):
                item = bag(name, min(self.limit(name), target["quantity"]), slot,
                           rotation=turn, durability=target["durability"])
                block = cells(item, self.sizes.get(name, (1, 1)))
                if not (block & taken) and all(x < 8 and y < 11 for x, y in block):
                    self.bag.append(item)
                    return True
        return False

    def set_data(self, loot, key, value):
        # __MODS5_LootSetData @18812-19404: undefined takes the key out and leaves the struct
        data = loot.get("mod_data")
        if value is None:
            if isinstance(data, dict):
                data.pop(key, None)
            return True
        if not isinstance(data, dict):
            data = loot["mod_data"] = {}
        data[key] = value
        return True

    def set_badge(self, loot, corner, key, colour=None, scale=.75):
        # __MODS5_LootSetBadge @10056-10736
        data = loot.get("mod_data")
        if key is None:
            if isinstance(data, dict) and isinstance(data.get("__r3b"), dict):
                data["__r3b"].pop(corner, None)
            return True
        if not isinstance(data, dict):
            data = loot["mod_data"] = {}
        data.setdefault("__r3b", {})[corner] = [key, colour, scale]
        return True

    def switch(self, lang):
        """The player picks another language in the settings."""
        self.lang = lang
        self.events["language_changed"](lang)

    def action_add(self, action, match):
        if (action, match) not in self.actions:      # adding it again changes nothing
            self.actions.append((action, match))
        return True

    def action_remove(self, action, match):
        if (action, match) in self.actions:
            self.actions.remove((action, match))
        return True

    def choose(self, loot):
        """Pick this mod's row of the item's menu."""
        self.events["item_action"](loot, self.actions[0][0])

    def context(self):
        ctx = self.G["__Mods_Context_Current"]
        return {"scripts": self.G} if isinstance(ctx, dict) and ctx.get("scripts") == -5 else None

    def api(self, version):
        funcs = {
            "ModApiGetVersion": lambda: version,
            "EventAssignFunction": self.events.__setitem__,
            "ModLog": self.logs.append, "ShowMessage": self.notices.append,
            "CoopNotice": lambda text, seconds: self.notices.append(text),
            "LanguageGetCurrent": lambda: self.lang,
            "KeyboardCheckPressed": lambda key: key == 121 and self.pressed,
            "KeyboardCheck": lambda key: key == 121 and self.down,
            "PlayerExists": lambda: self.player, "GameIsInHub": lambda: self.hub,
            "InventoryIsOpen": lambda: self.open,
            "InventoryGetItems": self.inventory,
            "InventoryAdd": self.add, "InventoryRemove": self.remove,
            "InventoryItemCount": lambda name: quantity(self.bag, name),
            "StashItemCount": lambda name: sum(quantity(tab, name) for tab in self.pages),
            "StashPageCount": lambda: len(self.pages),
            "StashGetPage": self.read, "StashSetPage": self.set_page,
            "FileDataWrite": lambda k, v: self.data.update({k: deepcopy(v)}),
            "FileDataRead": lambda k: deepcopy(self.data.get(k)),
            "FileDataDelete": lambda k: self.data.pop(k, None) is not None,
            "EquipmentGet": lambda slot: self.guns.get(slot),
            "ItemGetTracked": lambda name: self.needs.get(name, []),
            "ItemIsQuestItem": lambda name: name in self.quest,
            "ItemGetStackLimit": self.limit,
            "ItemGetCategory": lambda name: self.categories.get(name, "barter"),
            "ItemGetSize": lambda name: list(self.sizes.get(name, (1, 1))),
            "ItemExists": lambda name: name not in self.unknown,
            "JsonStringify": lambda obj, pretty: stringify(obj),
            "IsArray": lambda a: isinstance(a, list), "IsString": lambda a: isinstance(a, str),
            "IsStruct": lambda a: isinstance(a, dict),
            "IsNumber": lambda a: type(a) in (int, float),
            "ItemActionAdd": self.action_add, "ItemActionRemove": self.action_remove,
            "SpriteCreateFromPixels": lambda k, w, h, f, x, y: self.sprites.update({k: (w, h, f)}),
            "LootGetData": lambda l, k: (l.get("mod_data") or {}).get(k),
            "LootSetData": self.set_data, "LootSetBadge": self.set_badge,
            "ArrayDelete": lambda a, i, n: a.__delitem__(slice(int(i), int(i + n))),
            "ScriptGet": lambda n: self.context()["scripts"].get(n) if self.context() else None,
            "ArrayPush": list.append, "ArrayLength": len, "ArrayContains": lambda a, k: k in a,
            "StructGet": lambda o, k: self.G.get(k) if o == -5 else dict.get(o, k),
            "StructSet": lambda o, k, v: (self.G if o == -5 else o).__setitem__(k, v),
            "StructExists": lambda o, k: k in (self.G if o == -5 else o),
            "StructRemove": lambda o, k: (self.G if o == -5 else o).pop(k, None),
            "StructGetNames": lambda obj: list(obj), "Min": min, "Max": max, "Floor": int,
            "String": lambda v: str(int(v)) if isinstance(v, float) and v.is_integer() else str(v),
        }
        def wrap(fn):
            return lambda env, *args: fn(*args)
        return {"vk_f10": 121, **{name: wrap(fn) for name, fn in funcs.items()}}
