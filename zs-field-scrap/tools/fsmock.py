"""Offline mock of the parts of ZERO Sievert 1.5.1 that the Field Scrap mod touches.

It runs the mod's real init.script (through tools/catspeak.py) against a Python model of:
  * the game's scrap code, written after its bytecode (VM/data.win, disassembled):
      scrap_get_quantity(type, loot)   weapon: quantity * ceil(value * dur/100 * 0.004 * sk_k[68]
                                       * skill * forge); forge = 1 in the hub, else 0.75 with the
                                       Forge (module 8) at level >= 4, else 0.5; skill = 1 (+ Scrap
                                       Lord's scrapped_material_multiplier when obtained)
      loot_get_durability(loot)        loot.durability, 100 when missing
      loot_action_get_array            "Scrap" when (in the hub or Forge level > 2) and the item's
                                       scrap is not "none"; then the mods' rows (push unique)
      loot_action_scrap_now            the game's own Scrap (the hub path): space check, remove,
                                       add the scrap
  * the undocumented GML interface (__katspeak_get_gml_interface) and global access through -(5)
  * the documented Mod API calls the mod uses (item actions, LootTake, InventoryAdd,
    InventoryHasSpace, FileData, timers, co-op checks, notices, events).

A model, not the game: what it says about the game is only as good as the reading of the docs and
the bytecode. Choices the docs leave open are switches (add_merges, space_lies, hover, ...), so the
tests can run the mod under each.
"""

from __future__ import annotations

import copy
import json
import math
import os

import catspeak

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_DIR = os.path.join(os.path.dirname(HERE), "mod")
MOD_NAME = "Field Scrap"
MOD_ID = "field_scrap"

# id: category, scrap, value, size (w, h), stack, weight
ITEMS = {
    "ak74": ("weapon", "weapon", 30000, (4, 2), 1, 3.3),
    "aa12": ("weapon", "weapon", 55000, (4, 2), 1, 4.3),
    "barrett": ("weapon", "weapon", 160000, (6, 2), 1, 8.5),
    "mosin": ("weapon", "weapon", 9000, (5, 1), 1, 4.0),
    "pm": ("weapon", "weapon", 4000, (2, 1), 1, 0.7),
    "gun_material": ("weapon", "material", 20000, (3, 2), 1, 3.0),  # a modded gun that gives material
    "gun_none": ("weapon", "none", 20000, (3, 2), 1, 3.0),          # a gun that can't be scrapped
    "no_item": ("weapon", "none", 0, (1, 1), 1, 0.0),
    # weapon parts give material scrap (w_mod.json: every part has "scrap" : "material")
    "mod_mosin_stock_1": ("w_mod", "material", 800, (2, 1), 1, 0.5),
    "mod_scope_pso": ("w_mod", "material", 3000, (2, 1), 1, 0.4),
    "mod_mag_ak_30": ("w_mod", "material", 400, (1, 2), 1, 0.3),
    "ammo_545x39": ("ammo", "ammo", 10, (1, 1), 60, 0.01),
    "ammo_762x54R": ("ammo", "ammo", 20, (1, 1), 40, 0.02),
    "scrap_weapon": ("barter", "none", 30, (1, 1), 50, 0.05),
    # stack sizes as barter.json (1.5.1): material 50, food 20, med 20, ammo 100, armor 40
    "scrap_material": ("barter", "none", 20, (1, 1), 50, 0.02),
    "scrap_food": ("barter", "none", 20, (1, 1), 20, 0.02),
    "scrap_med": ("barter", "none", 20, (1, 1), 20, 0.02),
    "scrap_ammo": ("barter", "none", 20, (1, 1), 100, 0.02),
    "scrap_armor": ("barter", "none", 20, (1, 1), 40, 0.02),
    "bandage": ("medication", "med", 100, (1, 1), 5, 0.1),
    "canned_meat": ("consumable", "food", 900, (1, 1), 5, 0.4),
    "vodka": ("consumable", "none", 2000, (1, 2), 1, 0.5),         # a consumable that can't be scrapped
    "vest_6b2": ("armor", "armor", 21000, (2, 3), 1, 6.0),
    "injector_adrenaline": ("injector", "med", 15000, (1, 1), 1, 0.1),
    "headset_lamp1": ("headset", "material", 8000, (2, 1), 1, 0.5),
    "bolts": ("barter", "material", 500, (1, 1), 10, 0.1),
    "gold_chain": ("barter", "none", 15000, (1, 1), 1, 0.1),
    "key_shed": ("key", "none", 100, (1, 1), 1, 0.05),
}
SCRAP_ITEM = {"weapon": "scrap_weapon", "material": "scrap_material", "med": "scrap_med",
              "food": "scrap_food", "ammo": "scrap_ammo", "armor": "scrap_armor"}
OWN = ["player inventory", "weapon slot 1", "weapon slot 2"] + ["quick slot %d" % i for i in range(1, 7)]


class MockError(Exception):
    pass


class GmlError(Exception):
    """A GML runtime error. In a mod callback, mods_perform_event catches it: 'Code failure' popup."""


class GmlMethod:
    def __init__(self, fn, name):
        self.fn = fn
        self.name = name

    def __call__(self, env, *args):
        return _cat(self.fn(*args))


def _cat(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return float(v)
    return v


def gun(item, durability=100.0, mods=None, ammo=None, ammo_q=0, x=0.0, y=0.0, placement="player inventory",
        quantity=1.0, parts_data=None):
    slots = ["att_1", "magazine", "att_2", "handguard", "att_3", "att_4", "brake", "scope", "stock", "grip",
             "barrel"]
    m = {s: "no_item" for s in slots}
    m.update(mods or {})
    return {"item": item, "quantity": float(quantity), "durability": float(durability), "x": float(x),
            "y": float(y), "rotation": 0.0, "placement": placement, "seen": True, "jammed": False,
            "weapon_fire_mode": "automatic", "ammo_id": ammo or "ammo_545x39", "ammo_quantity": float(ammo_q),
            "mods": m, **({"mod_parts_data": parts_data} if parts_data else {})}


class Game:
    def __init__(self, strict_and_or=False, no_bridge=False, missing_fns=(), registry_key=MOD_NAME,
                 shared_gml=False, factory_throws=0, lang="english", saved_settings=None, settings_ready=True):
        self.strict_and_or = strict_and_or
        self.no_bridge = no_bridge
        self.missing_fns = set(missing_fns)
        self.registry_key = registry_key
        self.shared_gml = shared_gml
        self.factory_throws = factory_throws   # the GML factory throws this many times
        self.names = {}                        # display names (default "Name of <id>")
        self.lang = lang                       # the language picked in the settings (LanguageGetCurrent)
        # the world
        self.room = "r_main_menu"
        self.player = False
        self.inv_open = False
        self.trading = False
        self.coop_active = False
        self.coop_host = True
        self.base_level = {8: 3, 5: 1}
        self.skills = set()
        self.bag_cells = 60
        self.bag = []
        self.slots = {"weapon slot 1": None, "weapon slot 2": None, "armor slot": None, "headset slot": None,
                      "backpack slot": None, **{"quick slot %d" % i: None for i in range(1, 7)}}
        self.container = None        # the open container: a list of loot
        self.ui, self.target = {}, 5.0
        self.context, self.roots, self.ui_files = ["base"], ["base"], {}
        self.key_on, self.keys_built, self.broken = False, 0, False     # the Scrap all button
        self.drag_on, self.tracked, self.quest = None, set(), set()
        self.pet = False             # the container is a pet's pack
        self.ground = []             # the other side of the bag's own screen
        self.window = None           # another mod's own window (ContainerOpen) is what is open
        self.trader_stock = []
        self.tables = {"buy inventory": [], "sell inventory": []}   # the trade screen's tables
        # The bag as the game last saved it ("Inventory/items"). The screen is built from it when the
        # inventory opens; while open, drags, InventoryAdd and LootTake change only the screen, and the
        # record is written again on close or by inventory_write_to_db. InventoryHasSpace reads it.
        self.record = None           # None while the inventory is closed: then the record is the bag
        self.screen_writes = 0
        self.floor = []              # inventory_add_item puts what finds no place on the ground
        self.check_merges = True     # InventoryHasSpace counts room in part-filled stacks (the game)
        self.add_merges = False      # InventoryAdd tops up part-filled stacks (the game: it doesn't)
        self.space_lies = False      # InventoryHasSpace says yes even when the add then fails
        self.keep_on_death = True    # death puts back the bag from the raid's start (the user's
                                     # difficulty); False: everything carried is lost
        self.pre_raid = None         # (bag, slots) when the raid began
        self.hover = True            # inventory_item_hover fires for the item the menu was opened on
        self.take_refuses = False    # LootTake says no (a place the docs don't list, a screen change)
        self.files = {}
        self.saves = {}
        # the co-op server settings (kept on this PC, for every save) and the title-screen buttons
        self.settings = {}           # full key: the registered definition
        self.saved_settings = {} if saved_settings is None else saved_settings
        self.settings_ready = settings_ready   # False: the game has not read its settings yet
        self.host_settings = {}      # what the host has, for a guest
        self.buttons = {}            # id: (label, press)
        self.messages = []           # ShowMessage
        # the mod's runtime
        self.logs = []
        self.notices = []
        self.code_failures = []
        self.actions = []            # (action, match, ctx): ctx is the mod context that added the row
        self.action_scans = 0        # rows looked through by ItemActionAdd / ItemActionRemove
        self.weight_none = False
        self.events = {}
        self.timers = {}
        self.next_timer = 1
        self.vanilla_popups = []
        self.cut_notices = []
        self.weight_checks = 0
        self.G = {}
        self._init_globals()
        self._boot_mod()

    # -- globals and game scripts --------------------------------------------------------------
    def _init_globals(self):
        G = self.G
        G["Mods_Data"] = {}
        G["__Mods_Context_Current"] = None
        if not self.no_bridge:
            G["__katspeak_get_gml_interface"] = GmlMethod(self._factory, "__katspeak_get_gml_interface")
        sk = [1.0] * 120
        sk[68] = 1.15
        G["sk_k"] = sk
        G["skills_hunter_data"] = {"scraplord": {"scrapped_material_multiplier": 0.5}}
        # item_data[id].basic.scrap, as item_get_scrap reads it
        G["item_data"] = {i: {"basic": {"category": v[0], "scrap": v[1], "value": float(v[2]), "weight": v[5]}}
                          for i, v in ITEMS.items()}
        for name in ("scrap_get_quantity", "scrap_get_item", "item_get_scrap", "item_get_value", "item_get_weight",
                     "loot_get_durability", "base_module_get_level", "skill_hunter_obtained",
                     "ui_inventory_check_weight", "ux_confirm_open", "is_in_hub", "inventory_write_to_db",
                     "inventory_add_item", "uiGetData", "uiLayerGetRoot", "uiFindRelaxed",
                     "ui_convert_element_to_loot", "ui_convert_loot_to_element", "uiOpenExisting", "uiClose",
                     "uiFileExecute", "__uiFileEnsure", "__uiGlobal"):
            if name not in self.missing_fns:
                G[name] = GmlMethod(getattr(self, "g_" + name), name)
        if self.shared_gml:
            G["gml"] = self._factory()

    # the open container on the screen (ui_chest_populate): a grid of elements, each holding its loot
    def g_uiGetData(self):
        # player_action_open_inventory: the bag's own screen is a container without a target (the ground)
        self.ui.update(chest_using=self.inv_open and not self.trading, chest_target=None if self.container is None else self.target)
        return self.ui

    def g_uiLayerGetRoot(self, layer):
        return {"root": layer} if self.inv_open else None

    def g_uiFindRelaxed(self, root, name, quiet=False):
        if root is None:
            return None
        if name == "field scrap all":
            return {} if self.key_on else None
        if name == "container hint move":
            return {} if self.container is not None else None      # a pet's pack has it too
        assert name == "other inventory", name
        return {"__children": [{"__lootStruct": l} for l in (self.ground if self.container is None else self.container)]}

    def g___uiGlobal(self):
        return {"__contextStack": self.context, "__rootStack": self.roots}

    def g_uiOpenExisting(self, el):
        self.context.insert(0, el)
        self.roots.insert(0, el)

    def g_uiClose(self):
        if self.context.pop(0) is self.roots[0]:
            self.roots.pop(0)

    def g___uiFileEnsure(self, key):
        return self.ui_files.setdefault(key, {"__absolutePath": "nowhere"})

    def g_uiFileExecute(self, key):
        assert os.path.isfile(self.ui_files[key]["__absolutePath"]) and self.ui["fs_all_label"]
        if self.broken:
            self.context.insert(0, "half built")
            raise GmlError("the button")
        self.key_on = True
        self.keys_built += 1

    def g_ui_convert_element_to_loot(self, el):
        return el["__lootStruct"]

    def g_ui_convert_loot_to_element(self, loot, cls, where, root):
        assert cls == 77 and where == loot["placement"] == "other inventory" and 0 < loot["quantity"] <= ITEMS[loot["item"]][4], loot
        assert 0 <= loot["x"] <= 112 and 0 <= loot["y"] <= 160 and loot["x"] % 16 == loot["y"] % 16 == 0, loot
        for o in self.container:
            w, h = ITEMS[o["item"]][3]
            if o["rotation"] == 90:
                w, h = h, w
            x, y = (o["x"] + 1) // 16, (o["y"] + 1) // 16
            assert not (x <= loot["x"] / 16 < x + w and y <= loot["y"] / 16 < y + h), ("overlap", loot, o)
        self.container.append(loot)
        return {"__lootStruct": loot}

    # the game's scripts (bytecode order)
    def g_is_in_hub(self):
        return self.room == "r_hub"

    def g_item_get_scrap(self, item):
        return ITEMS[item][1] if item in ITEMS else "none"

    def g_item_get_value(self, item):
        return float(ITEMS[item][2])

    def g_item_get_weight(self, item):
        if self.weight_none:       # a test switch: the weight read through the GML interface fails
            return None
        return float(ITEMS[item][5])

    def g_scrap_get_item(self, t):
        return SCRAP_ITEM.get(t, "none")

    def g_loot_get_durability(self, loot):
        d = loot.get("durability")
        return 100.0 if d is None else d

    def g_base_module_get_level(self, m):
        return float(self.base_level.get(int(m), 0))

    def g_skill_hunter_obtained(self, s):
        return s in self.skills

    def g_ui_inventory_check_weight(self):
        self.weight_checks += 1
        return None

    def g_inventory_write_to_db(self):
        # every item on the screen but the other side's ("other inventory") becomes the bag record
        if self.inv_open:
            self.record = list(self.bag)     # the very items on the screen (ui_convert_element_to_loot)
            self.screen_writes += 1
        return None

    def g_inventory_add_item(self, item, q):
        """@680-2060: tops up every stack of the item in the saved bag (and quick slots), then places the
        rest beside what the saved bag holds; what finds no place goes on the ground."""
        bag = self.record if self.inv_open else self.bag
        lim, left = ITEMS[item][4], q
        for l in bag + [v for v in self.slots.values() if v is not None]:
            if l["item"] == item:
                put = max(0, min(left, lim - l["quantity"]))
                l["quantity"] += put
                left -= put
        while left > 0:
            if self.bag_cells - sum(self.cells(l["item"]) for l in bag) < self.cells(item):
                self.floor.append((item, left))
                break
            put = min(left, lim)
            l = {"item": item, "quantity": float(put), "durability": 100.0, "x": 0.0, "y": 0.0,
                 "rotation": 0.0, "placement": "player inventory"}
            bag.append(l)
            if self.inv_open:
                self.bag.append(l)
            left -= put
        return True

    def g_ux_confirm_open(self, kind, loot):
        self.vanilla_popups.append((kind, loot))
        return None

    def g_scrap_get_quantity(self, t, loot):
        q = loot["quantity"]
        weight = ITEMS[loot["item"]][5]
        value = self.g_item_get_value(loot["item"])
        dur = self.g_loot_get_durability(loot) / 100
        forge = 1
        if not self.g_is_in_hub():
            forge = 0.75 if self.g_base_module_get_level(8) >= 4 else 0.5
        skill = 1
        if self.g_skill_hunter_obtained("scraplord"):
            skill = skill + self.G["skills_hunter_data"]["scraplord"]["scrapped_material_multiplier"]
        k = self.G["sk_k"][68]
        # scrap_get_quantity@252-1888, each case in the game's order of operations
        if t == "none":
            return 0.0
        if t in ("material", "armor"):
            return q * math.ceil(value * dur * 0.002 * k * skill * forge)
        if t == "food":
            return q * math.ceil(value * 0.01 * k * skill * forge)
        if t == "med":
            return q * math.ceil(value * 0.002 * k * skill * forge)
        if t == "weapon":
            return q * math.ceil(value * dur * 0.004 * k * skill * forge)
        if t == "ammo":
            return math.ceil(50 * q * weight * k * skill * forge)
        raise MockError("Scrap type %r not recognised" % (t,))   # trace_error in the game

    def loot_action_get_array(self, loot):
        rows = []
        if self.g_is_in_hub() or self.g_base_module_get_level(8) > 2:
            if self.g_item_get_scrap(loot["item"]) != "none":
                rows.append("Scrap")
        for a, match, ctx in self.actions:
            if self.row_live(ctx) and self._covers(match, loot["item"]) and a not in rows:
                rows.append(a)
        return rows

    def row_live(self, ctx):
        """__mods5_it_action_matches: the row's context is a struct, enabled and compiled."""
        return isinstance(ctx, dict) and ctx.get("enabled") is True and not ctx.get("failed_to_compile")

    def _covers(self, match, item):
        if match == "*":
            return True
        if match.startswith("category:"):   # item_get_category: item_data[id].basic.category
            return self.G["item_data"][item]["basic"]["category"] == match[len("category:"):]
        return match == item

    # -- the world -----------------------------------------------------------------------------
    def enter_hub(self):
        self.room = "r_hub"
        self.player = True
        self.inv_open = False
        self.record = None
        self.container = None
        self.trading = False
        self.pre_raid = None
        self.fire("enter_hub")

    def enter_raid(self, area="forest"):
        self.room = "room1"
        self.player = True
        self.inv_open = False
        self.record = None
        self.pre_raid = copy.deepcopy((self.bag, self.slots))
        self.fire("map_generated", area, 0.0, True)
        self.fire("enter_raid")

    def extract(self, area="forest"):
        """A successful extraction: the raid's bag is kept; back to the hideout."""
        self.close_inventory()
        self.fire("raid_extracted", "player", area)
        self.enter_hub()

    def enter_interior(self):
        self.room = "r_i_house_wood_1"
        self.fire("map_generated", "interior", 0.0, True)

    def die(self):
        """Death in a raid (then the game goes back to the hideout: call enter_hub)."""
        self.fire("player_death")
        self.player = False
        self.inv_open = False
        self.record = None
        self.container = None
        if self.keep_on_death and self.pre_raid is not None:
            self.bag, self.slots = copy.deepcopy(self.pre_raid)
        else:
            self.bag = []
            self.slots = {k: None for k in self.slots}

    def save(self, name="slot1"):
        """Save the game. In a raid (e.g. a trade flushes the save) the bag saved is the one from the
        raid's start: the raid's own bag is kept only at extraction. Mod FileData is saved as it is."""
        if self.room == "r_hub" or self.pre_raid is None:
            self.saves[name] = copy.deepcopy((self.bag, self.slots, self.files))
        else:
            self.saves[name] = copy.deepcopy((self.pre_raid[0], self.pre_raid[1], self.files))

    def load(self, name="slot1"):
        """Quit (or crash) and load a save: back in the hideout."""
        self.room = "r_main_menu"
        self.player = False
        self.bag, self.slots, self.files = copy.deepcopy(self.saves[name])
        self.enter_hub()

    def open_inventory(self, container=None):
        self.inv_open = True
        self.key_on = False
        self.container = container
        self.record = copy.deepcopy(self.bag)

    def close_inventory(self):
        self.inv_open = False
        self.container = None
        self.record = None
        self.trading = False

    def drag(self, loot, to):
        """Drag an item between the bag and the open container (the screen only; the game sets the
        item's placement but not its x, y)."""
        if not self.inv_open:
            raise MockError("drag with the inventory closed")
        src = self.bag if any(l is loot for l in self.bag) else self.container
        dst = self.bag if to == "player inventory" else self.container
        if src is dst:
            return True
        if dst is self.bag and self.cells(loot["item"]) > self.free():
            return False
        src[:] = [l for l in src if l is not loot]
        dst.append(loot)
        loot["placement"] = to
        return True

    def where_is(self, loot):
        if any(l is loot for l in self.bag):
            return "player inventory"
        for k, v in self.slots.items():
            if v is loot:
                return k
        if self.container is not None and any(l is loot for l in self.container):
            return "other inventory"
        if any(l is loot for l in self.trader_stock):
            return "trader"
        for k, v in self.tables.items():
            if any(l is loot for l in v):
                return k
        return None

    def pick(self, loot, action="Scrap"):
        """Right-click the item and pick a row of its menu."""
        if not self.inv_open:
            raise MockError("the menu opens only on the inventory screen")
        where = self.where_is(loot)
        if where is None:
            raise MockError("the item is not on the screen")
        if self.hover:
            self.fire("inventory_item_hover", loot, where)
        rows = self.loot_action_get_array(loot)
        if action not in rows:
            return False
        if any(a == action and self.row_live(c) and self._covers(m, loot["item"]) for a, m, c in self.actions):
            self.fire("item_action", loot, action)
        elif action == "Scrap":
            self.g_ux_confirm_open("scrap", loot)
        return True

    # -- inventory model -----------------------------------------------------------------------
    def cells(self, item):
        w, h = ITEMS[item][3]
        return w * h

    def used(self):
        return sum(self.cells(l["item"]) for l in self.bag)

    def free(self):
        return self.bag_cells - self.used()

    def count(self, item):
        n = sum(l["quantity"] for l in self.bag if l["item"] == item)
        n += sum(v["quantity"] for v in self.slots.values() if v is not None and v["item"] == item)
        return n

    def space_for(self, item, q):
        bag = self.record if (self.inv_open and self.record is not None) else self.bag
        lim = ITEMS[item][4]
        room = 0
        if self.check_merges:
            room = sum(lim - l["quantity"] for l in bag if l["item"] == item and l["quantity"] < lim)
        rest = max(0, q - room)
        stacks = math.ceil(rest / lim)
        free = self.bag_cells - sum(self.cells(l["item"]) for l in bag)
        return stacks * self.cells(item) <= free

    def add(self, item, q, durability=100.0, mod_data=None):
        lim = ITEMS[item][4]
        q = max(1, min(lim, int(q)))  # kept between 1 and the stack size
        partial = [l for l in self.bag if l["item"] == item and l["quantity"] < lim] if self.add_merges else []
        rest = q - sum(lim - l["quantity"] for l in partial)
        if rest > 0 and self.cells(item) > self.free():
            return False  # all or nothing
        left = q
        for l in partial:
            put = min(left, lim - l["quantity"])
            l["quantity"] += put
            left -= put
        if left > 0:
            l = {"item": item, "quantity": float(left), "durability": float(durability),
                 "x": float(len(self.bag)), "y": 0.0, "rotation": 0.0, "placement": "player inventory"}
            if mod_data is not None:
                l["mod_data"] = copy.deepcopy(mod_data)  # LootSetData is kept (InventoryAdd.txt)
            self.bag.append(l)
        return True

    def take(self, loot):
        if not self.inv_open or self.take_refuses:
            return False
        where = self.where_is(loot)
        if where is None or where == "trader" or where in self.tables:
            return False
        if self.trading and where not in ("player inventory",) + tuple("quick slot %d" % i for i in range(1, 7)):
            return False  # while trading: the bag and the quick slots only (LootTake.txt)
        if where == "player inventory":
            self.bag = [l for l in self.bag if l is not loot]
        elif where in self.slots:
            self.slots[where] = None
        else:
            self.container[:] = [l for l in self.container if l is not loot]
        return True

    # -- mod runtime ---------------------------------------------------------------------------
    def _entry(self):
        return self.G["Mods_Data"].setdefault(self.registry_key, {
            "enabled": True, "file_path": MOD_DIR, "mod_name": self.registry_key, "mod_id": MOD_ID, "event_functions": {}})

    def fire(self, event, *args):
        fn = self.events.get(event)
        if fn is None:
            return
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.call(fn, *args)
        except (GmlError, MockError, catspeak.CatspeakError) as exc:
            self.code_failures.append("%s: %s" % (event, exc))
        finally:
            self.G["__Mods_Context_Current"] = prior

    def call(self, fn, *args):
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.call(fn, *args)
        except (GmlError, MockError, catspeak.CatspeakError) as exc:
            self.code_failures.append("call: %s" % exc)
        finally:
            self.G["__Mods_Context_Current"] = prior

    def step(self, seconds=1.0):
        """Run the game for a while: timers tick (not in the menu, nor without a player)."""
        steps = int(round(seconds * 60))
        for _ in range(steps):
            if not self.player or self.room == "r_main_menu":
                continue
            for h in list(self.timers):
                t = self.timers.get(h)
                if t is None:
                    continue
                t["left"] -= 1
                if t["left"] <= 0:
                    if t["repeat"]:
                        t["left"] += t["steps"]
                    else:
                        del self.timers[h]
                    prior = self.G["__Mods_Context_Current"]
                    self.G["__Mods_Context_Current"] = self._entry()
                    try:
                        self.env.call(t["fn"], float(h))
                    except (GmlError, MockError, catspeak.CatspeakError) as exc:
                        self.code_failures.append("timer: %s" % exc)
                        self.timers.pop(h, None)  # an error cancels the timer
                    finally:
                        self.G["__Mods_Context_Current"] = prior

    def set_language(self, lang):
        """The player picks another language in the settings."""
        self.lang = lang
        self.fire("language_changed", lang)

    # -- the co-op server settings and the title-screen buttons
    def host_value(self, key):
        d = self.settings.get(key)
        if d is None:
            return None
        v = self.saved_settings.get(key, d["default"]) if self.settings_ready else d["default"]
        return v

    def setting(self, key):
        """CoopGetSetting: a guest has the host's values."""
        if key not in self.settings:
            return None
        if self.coop_active and not self.coop_host:
            return self.host_settings.get(key, self.settings[key]["default"])
        return self.host_value(key)

    def host_sets(self, key, value):
        """The host's choice reaches this guest."""
        old = self.setting(key)
        self.host_settings[key] = value
        if old != value:
            self.fire("coop_setting_changed", key, old, value)

    def press(self, button):
        self.buttons[button][1](button)

    def labels(self):
        return [b[0] for b in self.buttons.values()]

    def reload_mods(self):
        self.settings = {}
        self.buttons = {}
        self.actions = []
        self.timers = {}
        self.events = {}
        self.G["Mods_Data"] = {}
        self._boot_mod()

    def _boot_mod(self):
        self.events = {}
        self.env = catspeak.ModEnv(self.builtins())
        if self.strict_and_or:
            self.env.__class__ = NoShortCircuitEnv
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.run_file(os.path.join(MOD_DIR, "init.script"))
        finally:
            self.G["__Mods_Context_Current"] = prior

    # -- the GML interface -----------------------------------------------------------------------
    def _factory(self):
        G = self.G
        if self.factory_throws > 0:
            self.factory_throws -= 1
            raise GmlError("the GML interface factory threw")
        if not self.shared_gml:
            assert G.get("is_vec3", None) is not None and G.get("is_vec4", None) is not None, \
                "factory called without the is_vec3/is_vec4 placeholders"
        api = {
            "variable_global_get": lambda n: G.get(n),
            "asset_get_index": lambda n: 77 if n == "class_ui_item" and "class_ui_item" not in self.missing_fns else -1,
            "variable_instance_get": self._instance_get,
            "file_exists": os.path.isfile,
            "method": lambda s, i: None,
            "is_method": lambda v: isinstance(v, GmlMethod),
        }
        return catspeak.CatStruct({k: (lambda f: (lambda env, *a: _cat(f(*a))))(f) for k, f in api.items()})

    def _instance_get(self, inst, key):
        if inst is None:
            raise GmlError("variable_instance_get: undefined is not an instance")
        return {"mods5_win": self.window, "dlc_pet": True if self.pet else None}.get(key)

    def _struct(self, s):
        return self.G if s == -5 else s

    def builtins(self):
        g = self

        def num(*vals):
            for v in vals:
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    raise MockError("expected a number, got %r" % (v,))

        def item_ok(i):
            if not isinstance(i, str):
                raise MockError("item id is not a string: %r" % (i,))

        def log(env, text):
            ctx = g.G.get("__Mods_Context_Current")
            if not isinstance(ctx, dict) or "mod_id" not in ctx:
                raise MockError("ModLog: the current mod context has no mod_id")
            g.logs.append(str(text))
            return True

        def struct_get(env, s, k):
            return s.get(k) if isinstance(s, dict) else None

        def struct_set(env, s, k, v):
            s = g._struct(s)
            if not isinstance(s, dict):
                raise MockError("StructSet on %r" % (s,))
            s[k] = v

        def struct_exists(env, s, k):
            s = g._struct(s)
            if not isinstance(s, dict):
                raise MockError("StructExists on %r" % (s,))
            return k in s

        def struct_remove(env, s, k):
            g._struct(s).pop(k, None)

        def struct_names(env, s):
            s = g._struct(s)
            if not isinstance(s, dict):
                raise MockError("StructGetNames on %r" % (s,))
            return list(s.keys())

        def script_get(env, name):
            ctx = g.G.get("__Mods_Context_Current")
            scripts = ctx.get("scripts") if isinstance(ctx, dict) else None
            scripts = g._struct(scripts) if scripts is not None else {}
            return scripts.get(name)

        def b_string(env, v):
            if v is None:
                return "undefined"
            if isinstance(v, bool):
                return "1" if v else "0"
            if isinstance(v, float):
                if v == int(v):
                    return str(int(v))
                return ("%.2f" % v).rstrip("0").rstrip(".")
            if isinstance(v, (list, dict)):
                return json.dumps(v, default=str)
            return str(v)

        def event_assign(env, ev, fn):
            g.events[ev] = fn
            g._entry()["event_functions"][ev] = fn

        def timer_create(env, sec, fn, repeat=False):
            num(sec)
            h = g.next_timer
            g.next_timer += 1
            steps = max(1, math.ceil(sec * 60))
            g.timers[h] = {"left": steps, "steps": steps, "fn": fn, "repeat": bool(repeat)}
            return float(h)

        def file_read(env, k, d=None):
            if not g.player:
                raise MockError("FileData read with no save loaded")
            return copy.deepcopy(g.files[k]) if k in g.files else d

        def file_write(env, k, v):
            if not g.player:
                raise MockError("FileData write with no save loaded")
            g.files[k] = json.loads(json.dumps(v))

        def item_exists(env, i):
            return isinstance(i, str) and i in ITEMS

        def item_category(env, i):
            item_ok(i)
            return ITEMS[i][0] if i in ITEMS else ""

        def item_name(env, i):
            item_ok(i)
            return g.names.get(i, "Name of " + i)

        def stack_limit(env, i):
            item_ok(i)
            if i not in ITEMS:
                raise MockError("ItemGetStackLimit on unknown %r" % (i,))
            return float(ITEMS[i][4])

        def item_size(env, i):
            item_ok(i)
            return [float(v) for v in ITEMS[i][3]]

        def action_add(env, a, match="*"):
            if not isinstance(a, str) or len(a) > 64:
                return False
            ctx = g.G.get("__Mods_Context_Current")
            g.action_scans += len(g.actions)        # the game looks through every row for this one
            if not any(x[0] == a and x[1] == match and x[2] is ctx for x in g.actions):
                g.actions.append((a, match, ctx))
            return True

        def action_remove(env, a, match="*"):
            if not isinstance(a, str):
                return False
            ctx = g.G.get("__Mods_Context_Current")
            g.action_scans += len(g.actions)
            g.actions = [x for x in g.actions if not (x[0] == a and x[1] == match and x[2] is ctx)]
            return True

        def loot_take(env, loot):
            if not isinstance(loot, dict):
                raise MockError("LootTake on %r" % (loot,))
            return g.take(loot)

        def inv_add(env, loot):
            if not g.player:
                return False
            i = loot.get("item")
            if i not in ITEMS:
                raise MockError("InventoryAdd of unknown %r" % (i,))
            num(loot.get("quantity", 1))
            md = loot.get("mod_data")
            if md is not None and not isinstance(md, dict):
                raise MockError("mod_data must be a struct")
            return g.add(i, loot.get("quantity", 1), loot.get("durability", 100.0), md)

        def inv_space(env, i, q=1):
            num(q)
            if i not in ITEMS:
                return False
            if g.space_lies:
                return True
            return g.space_for(i, q)

        def own(key):
            return key if ":" in key else MOD_ID + ":" + key

        def setting_register(env, key, d):
            if own(key) in g.settings:
                raise MockError("setting %r is already registered" % key)
            if not isinstance(d, dict) or not d.get("values") or d.get("default") not in d["values"]:
                raise MockError("bad setting %r" % (d,))
            g.settings[own(key)] = d
            return True

        def setting_set(env, key, v):
            k = own(key)
            if (g.coop_active and not g.coop_host) or k not in g.settings or not g.settings_ready:
                return False
            if v not in g.settings[k]["values"]:
                return False
            old = g.host_value(k)
            if old != v:
                g.saved_settings[k] = v
                g.fire("coop_setting_changed", k, old, v)
            return True

        def button_add(env, i, label, fn):
            if not isinstance(label, str) or len(label) > 48:
                raise MockError("button label %r" % (label,))
            if i not in g.buttons and len(g.buttons) >= 4:
                raise MockError("too many buttons")
            g.buttons[i] = (label, lambda key: g.call(fn, key))
            return True

        def timer_exists(env, h):
            return isinstance(h, (int, float)) and int(h) in g.timers

        def inv_items(env):
            if not g.player:
                return []
            items = g.bag + [v for k, v in g.slots.items() if v is not None and k.startswith("quick")]
            return items if g.inv_open else copy.deepcopy(items)

        def notice(env, text, sec=3):
            num(sec)
            g.notices.append(str(text))
            if len(str(text)) > 200:
                g.cut_notices.append(str(text))  # the game cuts a notice at 200 characters
            return True

        def push(env, arr, *vals):
            if not isinstance(arr, list):
                raise MockError("ArrayPush on %r" % (arr,))
            arr.extend(vals)

        def array_length(env, a):
            if not isinstance(a, list):
                raise MockError("ArrayLength on %r" % (a,))
            return float(len(a))

        def clamp(env, v, lo, hi):
            num(v, lo, hi)
            return max(lo, min(hi, v))

        def ceil(env, v):
            num(v)
            return float(math.ceil(v))

        def floor(env, v):
            num(v)
            return float(math.floor(v))

        def b_min(env, *v):
            num(*v)
            return min(v)

        return {
            "ModLog": log,
            "ShowDebugMessage": lambda env, t: None,
            "StructExists": struct_exists,
            "StructGet": struct_get,
            "StructSet": struct_set,
            "StructRemove": struct_remove,
            "StructGetNames": struct_names,
            "ScriptGet": script_get,
            "IsStruct": lambda env, v: isinstance(v, dict),
            "IsArray": lambda env, v: isinstance(v, list),
            "IsNumber": lambda env, v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "IsString": lambda env, v: isinstance(v, str),
            "ArrayLength": array_length,
            "ArrayPush": push,
            "String": b_string,
            "Clamp": clamp,
            "Ceil": ceil,
            "Floor": floor,
            "Min": b_min,
            "Max": lambda env, *v: (num(*v), max(v))[1],
            "ItemGetSize": item_size,
            "LanguageGetCurrent": lambda env: g.lang,
            "GameIsInHub": lambda env: g.room == "r_hub",
            "PlayerExists": lambda env: g.player,
            "InventoryIsOpen": lambda env: g.inv_open,
            "ItemDragGet": lambda env: g.drag_on,
            "ItemIsQuestItem": lambda env, i: i in g.quest,
            "ItemGetTracked": lambda env, i: [{"kind": "craft"}] if i in g.tracked else [],
            "ArrayDelete": lambda env, a, i, n: a.__delitem__(slice(int(i), int(i + n))),
            "CoopIsActive": lambda env: g.coop_active,
            "CoopIsHost": lambda env: (not g.coop_active) or g.coop_host,
            "CoopNotice": notice,
            "CoopSettingRegister": setting_register,
            "CoopGetSetting": lambda env, k: g.setting(own(k)),
            "CoopSettingSet": setting_set,
            "MainMenuButtonAdd": button_add,
            "ShowMessage": lambda env, t: g.messages.append(str(t)),
            "EventAssignFunction": event_assign,
            "TimerCreate": timer_create,
            "TimerExists": timer_exists,
            "InventoryGetItems": inv_items,
            "FileDataRead": file_read,
            "FileDataWrite": file_write,
            "ItemExists": item_exists,
            "ItemGetCategory": item_category,
            "ItemGetName": item_name,
            "ItemGetStackLimit": stack_limit,
            "ItemActionAdd": action_add,
            "ItemActionRemove": action_remove,
            "LootTake": loot_take,
            "InventoryAdd": inv_add,
            "InventoryHasSpace": inv_space,
        }


class NoShortCircuitEnv(catspeak.ModEnv):
    """`and` / `or` evaluate both sides (the game's Catspeak may not short-circuit)."""


_orig_logical = catspeak.ModEnv._ev_Logical


def _ev_logical(self, node, frame):
    if type(self) is NoShortCircuitEnv and node.op in ("and", "or"):
        what = "operand of '%s'" % node.op
        left = self._truth(self._eval(node.left, frame), frame, node, what)
        right = self._truth(self._eval(node.right, frame), frame, node, what)
        return (left and right) if node.op == "and" else (left or right)
    return _orig_logical(self, node, frame)


catspeak.ModEnv._ev_Logical = _ev_logical
