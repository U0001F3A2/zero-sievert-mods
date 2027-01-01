"""A stand-in for the parts of ZERO Sievert 1.5.1 that Module Reinforcement touches.

Modelled on the game's code (VM/data.win 1.5.1) as read for this mod:
  * obj_controller Begin Step (@508) runs lista_skill_factor: every sk_k[0..76] is reset, then each
    installed module's arm for its exact level adds to (+=) or sets (=) its sk_k entries
    (tests/data, extracted from the bytecode by tools/extract_lsf.py). Right after it, the status
    effects: for oo = 0, 1, 2 with s = status_state_now[oo]: s == 0 adds status_f1[oo][0] * sk_k[72]
    and s = 2..4 adds status_f1[oo][s] * sk_k[73] to sk_k[6 / 1 / 7] (@520-2400).
  * obj_player Begin Step fires the mods' step_begin_event (@36); obj_player Step reads the stats
    (player_step_personal_stats @108) and then fires step_normal_event (@300). Each mod callback runs
    in mods_object_perform_callback: a try/catch that reports the error and goes on.
  * crafting_material_count (bag + stash), inventory_and_stash_remove_item, scr_increase_storage_slot
    (adds to storage_slot_unlocked, no clamp), ChestSetItemDropChance (global.chest_data[id]).
  * Instance order per room: in r_hub obj_controller is placed in the room (instance #0) and the
    player comes later; in raids obj_map_generator's Create makes the player first, then the
    controller (player_create @8004, instance_create_layer(obj_controller) @8016). Mod objects
    (obj_mod_generic, index 1055 > obj_controller 377) are made later still. Begin Step runs in that
    order (an assumption the mod checks at run time).
  * Raids switch off instances outside a 960 x 540 region around the view (instance_deactivate_region).
  * The controller's Begin Step also refreshes the player's carry limit every 30 frames
    (inventory_check_weight @3720-3800: max_weight = max(inventory_calculate_max_weight(backpack_now)
    + the mods' carry_weight modifiers, 0), where inventory_calculate_max_weight = 9 + backpack +
    sk_k[1] + ...); PlayerAddModifier("carry_weight") refreshes it at once. The Jogger perk
    (scr_player_movement @3808, obj_player Step) reads inventory_calculate_max_weight directly.
  * inventory_and_stash_remove_item returns true when the whole quantity came out (@2400-2420); it
    fires item_removed on the way, where another mod may hand an item back (`rebate`).
  * crafting_remove_raw_materials(recipe): what crafting and the build screen pay with. For each
    crafting_items_array / crafting_item_quantity_array pair (a string id, a count above 0) it calls
    inventory_and_stash_remove_item(id, count, true) (@268) and returns nothing.
  * inventory_add_item(id, count): fills stacks in the bag, then free places (`bag_room` items here);
    what does not fit goes into a box at the player's feet (@1788-2448; `floor`).
  * Storage cases of another mod (`cased`), as ZS+ describes its own ("crafting, hideout building ...
    see and use what's inside"). ZS+'s code was not read: `case_hook` picks where the cases are reached.
    Counted always; taken from by "remove" (the remove function), "recipe"
    (crafting_remove_raw_materials) or "callers" (only the game's own screens: not by any call here).
  * crafting_material_count leaves out equipped gear and quick slots; inventory_and_stash_remove_item
    takes them too unless its third argument is true.
The readers are modelled by `seen`: sk_k as obj_player's Step reads it, before the mods' step_normal.

The build screen (base_site_open, base_site.ui, ZS_vanilla/ui/base_site_built.ui):
  * __uiGlobal() holds __fileDict (path key -> file entry {__path, __absolutePath, __hash,
    __function}), __fileDirectory ("") and __dataStruct (`data` in .ui files). __uiFileEnsure makes an
    entry with __absolutePath = __fileDirectory + key. Opening a built slot (sl_free != 0) builds the
    body from the entry's __absolutePath. `open_site` / `close_site` / `click_upgrade` stand for the
    player; the body is either the vanilla card or a line-by-line model of the mod's
    ui/mr_site_built.ui (steps after the Begin Steps, then the draw). Its draw checks every field the
    game's base_card_draw reads (gml_Script_base_card_draw: width, module, name, level, line,
    desc_rows, y_line, y_panels, panels[].x/w/title/lines/rows/cols, panel_h, note.text/col, y_note,
    and with no note mats[].item/have/need, oks, rects, y_mats, short, short_rows).
  * base_card_layout(m, W, pick) at the top level: one panel and a note; below it two panels and the
    materials. The other helpers (wrap, rows height, ux_mat_rects, pda_wrap, titles) are simple
    stand-ins with the game's English strings.
  * The Track toggle: ux_toggle_width(label) = 84 + menu_text_width(label); ux_toggle_draw(x, y, on, label,
    lit) (gml_Script_ux_toggle_draw @9896). ux_site_rect("site track") with Upgrade hidden (the top level):
    [1784 - width - 8, 904, 1784, 960].
Tracking (scripts item_tracking_*, base_tracking_prune):
  * The save keeps tracked kit ids (db_read_ext("general", "tracking", "items"); here db["tracking"]). item_tracking_reset
    makes global.item_tracking_dict a new struct (__item_tracking_init), adds the tracked quests' items
    (tracking type quest), then for each tracked kit its recipe's materials: material -> array of
    {track_type "tracking type craft", item_get kit, item_req material, item_req_n the recipe's count}.
    Loading a save resets it (quest_load, scr_load_tracked_craft); base_load first drops tracked kits
    whose level is built (base_tracking_prune, keys without "#").
  * Readers: item_is_tracked (the key exists: the marks in loot, bag, stash); the tooltip's lines
    (ui_inventory_tooltip_tracked_lines @8068: is_struct, track_type, item_get -> item_get_name or
    questid, item_req_n; merged per source as lo-hi); Mod API ItemGetTracked (track_type, item_req_n,
    item_get / questid). A field these read that is missing, or of the wrong type, stops the game here.
"""

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import catspeak  # noqa: E402

MOD_DIR = os.path.join(ROOT, "mod")
DATA = os.path.join(ROOT, "tests", "data")
MOD_NAME = "Module Reinforcement"
MOD_ID = "module_reinforcement"

LSF = json.load(open(os.path.join(DATA, "lsf_table.json")))
LSF_DEFAULTS = {int(k): v[0] for k, v in json.load(open(os.path.join(DATA, "lsf_defaults.json"))).items()}
# indices the defaults block resets that no module uses, as far as this mod cares: 6 and 7 (stamina
# regen and the third status target) start at 1 (lista_skill_factor @460, @536); the rest at 0.
SK_LEN = 77
SK_DEFAULT = [LSF_DEFAULTS.get(i, 1.0 if i in (6, 7) else 0.0) for i in range(SK_LEN)]
STATUS_TARGETS = [6, 1, 7]

VANILLA_MAX = [0, 4, 4, 2, 2, 2, 2, 2, 4, 2, 2, 4, 2]
STORAGE, KITCHEN, SCAVENGER = 2, 4, 9
COMPONENT = ["", "med_station", "storage", "bed", "kitchen", "recycling", "gym", "shooting_range",
             "forge", "scavenger", "garden", "ammo", "workshop"]   # base_component_to_name
DISPLAY = ["", "Medical station", "Storage", "Bed", "Kitchen", "Recycling station", "Gym",
           "Shooting range", "Forge", "Scavenger", "Garden", "Ammo station", "Workshop"]
SLOT_XY = [(272, 848), (272, 960), (272, 1024), (192, 848), (128, 848), (192, 1024), (128, 1024)] + \
          [(1400 + 64 * (i % 4), 120 + 80 * (i // 4)) for i in range(8)]
BASE_CARRY = 9.0
HUB_ORDER = ["controller", "player", "helpers"]
RAID_ORDER = ["player", "controller", "helpers"]
SCAV_VANILLA = {"chance_uncommon": 35.0, "chance_rare": 15.0, "chance_legendary": 0.2, "chance_epic": 3.0}
MATERIALS = ["scrap_metal", "wires", "duct_tape", "screws", "gas_pipe", "electronic_parts"]
STATUS_F1 = [[0.5, 0, -0.2, -0.4, -0.6], [3.0, 0, -1.0, -2.0, -3.0], [0.25, 0, -0.1, -0.3, -0.5]]


KIT_WORD = {"med_station": "Infirmary", "bed": "Bedroom", "shooting_range": "shooting range"}


def kit_name(m, n):
    """upgrade_base_kit.json names its kits "Building kit: gym 2", "Building kit: Infirmary 4" and so on."""
    return "Building kit: %s %d" % (KIT_WORD.get(COMPONENT[m], COMPONENT[m]), n)


def recipe_materials(m, lvl_req):
    """The mock's kit recipe for module m, level lvl_req -> lvl_req + 1: two or three materials."""
    a = MATERIALS[m % len(MATERIALS)]
    b = MATERIALS[(m + 2) % len(MATERIALS)]
    out = [[a, 2 + lvl_req + m % 3], [b, 1 + lvl_req]]
    if m % 2 == 0:
        out.append([MATERIALS[(m + 4) % len(MATERIALS)], 3])
    return out


UI_KEY = "ZS_vanilla/ui/base_site_built.ui"
MOD_PATH = "C:/Steam/steamapps/common/ZERO Sievert/Mods/Module Reinforcement"   # Mods_Data[..].file_path
MOD_UI = MOD_PATH + "/ui/mr_site_built.ui"
BODY_MD5 = "115c46329a91a70ae6e3a7eea02a3ba8"   # ZS_vanilla/ui/base_site_built.ui, 1.5.1
CARD_KEY = "ZS_vanilla/ui/base_card.ui"
CARD_MD5 = "1595bd10f1547f4806be69d4eafa35e0"   # ZS_vanilla/ui/base_card.ui, 1.5.1
SITE_RECTS = {"card built": [144.0, 112.0, 1776.0, 880.0], "site build": [1424.0, 896.0, 1784.0, 968.0],
              "site back": [136.0, 896.0, 416.0, 968.0],
              "site track": [1784.0 - (84.0 + 16.0 * 5) - 8, 904.0, 1784.0, 960.0]}   # "Track", Upgrade hidden
EN = {"ui.ux_base_now": "Now: [LEVEL]", "ui.ux_base_next_level": "Next level: [LEVEL]",
      "ui.ux_base_short": "Short: [ITEMS]", "ui.ux_base_level_short": "Lv [LEVEL]", "ui.base_upgrade": "Upgrade",
      "ui.base_max_level": "This module is at its highest level.", "ui.base_track": "Track",
      "item.needed_x_item_to_craft": "Needed [AMOUNT_REQUIRED] to craft: [ITEM_NAME]",
      "quest.item.needed_x_for_quest": "Needed [AMOUNT_REQUIRED] for quest: [QUEST_NAME]"}   # english.csv 2457-2458
# the same rows in korean.csv (corean.csv has the same text for these) and the two Chinese ones
KO = {"ui.ux_base_now": "현재: [LEVEL]", "ui.ux_base_next_level": "다음 레벨: [LEVEL]",
      "ui.ux_base_short": "부족: [ITEMS]", "ui.ux_base_level_short": "Lv [LEVEL]", "ui.base_upgrade": "강화",
      "ui.base_max_level": "이 모듈은 최대 레벨입니다.", "ui.base_track": "추적"}
ZH = {"ui.ux_base_now": "当前：[LEVEL]", "ui.ux_base_next_level": "下一级：[LEVEL]",
      "ui.ux_base_short": "缺少：[ITEMS]", "ui.ux_base_level_short": "[LEVEL]级", "ui.base_upgrade": "升级",
      "ui.base_max_level": "该模块已达到最高等级。", "ui.base_track": "追踪"}
ZHT = {"ui.ux_base_now": "目前：[LEVEL]", "ui.ux_base_next_level": "下一級：[LEVEL]",
       "ui.ux_base_short": "缺少：[ITEMS]", "ui.ux_base_level_short": "Lv [LEVEL]", "ui.base_upgrade": "升級",
       "ui.base_max_level": "此模組已達最高等級。", "ui.base_track": "追蹤"}
GAME_TEXT = {"korean": KO, "corean": KO, "chinese_simplified": ZH, "chinese_traditional": ZHT}   # any other language: EN here
DISPLAY_KO = ["", "의무실", "보관함", "침실", "주방", "재활용 센터", "체육관", "사거리", "대장간", "청소부", "정원",
              "탄약 생산자", "작업장"]
DISPLAY_ZH = ["", "医务室", "仓库", "休息室", "厨房", "回收站", "健身房", "试枪区", "锻造台", "拾荒者", "园圃", "制弹机",
              "工坊"]
DISPLAY_ZHT = ["", "醫務室", "儲藏室", "臥室", "廚房", "回收中心", "健身房", "射擊場", "鍛造爐", "拾荒者", "花園",
               "彈藥生產器", "工作坊"]
GAME_MODULES = {"korean": DISPLAY_KO, "corean": DISPLAY_KO, "chinese_simplified": DISPLAY_ZH,
                "chinese_traditional": DISPLAY_ZHT}
ITEM_KO = dict(zip(MATERIALS, ["고철", "전선", "덕트 테이프", "나사", "가스관", "전자 부품"]))
ITEM_ZH = dict(zip(MATERIALS, ["废金属", "电线", "胶带", "螺丝", "煤气管", "电子零件"]))
ITEM_ZHT = dict(zip(MATERIALS, ["廢金屬", "電線", "膠帶", "螺絲", "瓦斯管", "電子零件"]))
GAME_ITEMS = {"korean": ITEM_KO, "corean": ITEM_KO, "chinese_simplified": ITEM_ZH, "chinese_traditional": ITEM_ZHT}
TRACK_CRAFT = "tracking type craft"
TRACK_QUEST = "tracking type quest"


def gml_string(v):
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else repr(v)
    return str(v)


class UiFatal(Exception):
    """What the game would stop on with an error (a field the card draw needs is missing, ...)."""


class GmlError(Exception):
    """A GML runtime error."""


class GmlMethod:
    """A GML function value. Called from Catspeak as fn(env, *args)."""

    def __init__(self, fn, name):
        self.fn = fn
        self.name = name

    def __call__(self, env, *args):
        return self.fn(*args)


def _cat(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return float(v)
    return v


class Game:
    def __init__(self, mod_enabled=True, strict_and_or=False, hub_order=None, raid_order=None, slots=7,
                 registry_key=MOD_NAME, no_bridge=False, chest_reload=False, base_lvl_max=None,
                 missing_fns=(), fns_in_globals=True, no_recipes=(), status_arrays=True,
                 short_removal=False, toast=True, spawn_returns=True, cull=True, rebate=False,
                 removal_answers=True, body_md5=BODY_MD5, mod_ui_file=True, ui_prior=None,
                 body_compiles=True, file_path=MOD_PATH, card_md5=CARD_MD5, ui_kit=True, no_toggle=False,
                 case_hook=None, bag_room=None, language="english"):
        self.language = language             # LanguageGetCurrent()
        self.case_hook = case_hook           # None, "remove", "recipe" or "callers"
        self.cased = {}                      # item -> count in another mod's storage cases
        self.bag_room = bag_room             # how many items inventory_add_item can place (None: all)
        self.floor = {}                      # item -> count in the box at the player's feet
        self.quick_room = {}                 # item -> room left in its stack on a quick slot
        self.stuck = set()                   # items no call gets out of the cases
        self.recipe_calls = []
        self.rebate = rebate
        self.removal_answers = removal_answers   # False: the remove function returns nothing
        self.orders = {"r_hub": list(hub_order or HUB_ORDER), "r_raid": list(raid_order or RAID_ORDER)}
        self.spawn_returns = spawn_returns
        self.cull = cull
        self.mod_object_types = {}
        self.cull_all = False
        self.instances = []
        self.modifiers = {}
        self.weight_timer = 0
        self.gear = {}
        self.slots = slots
        self.registry_key = registry_key
        self.no_bridge = no_bridge
        self.chest_reload = chest_reload   # the game reloads chest_data on entering the hub
        self.missing_fns = set(missing_fns)
        self.fns_in_globals = fns_in_globals
        self.no_recipes = set(no_recipes)  # modules whose top kit recipe the game lacks
        self.short_removal = short_removal  # inventory_and_stash_remove_item takes one less
        self.toast = toast
        self.strict_and_or = strict_and_or
        self.logs = []
        self.toasts = []
        self.debug = []
        self.code_failures = []
        self.lang = []
        self.frame = 0
        self.room = "r_main_menu"
        self.player = None
        self.interact = {}
        self.events = {}
        self.obj_scripts = {}
        self.saves = {}
        self.save_name = None
        self.files = None
        self.items = {}
        self.seen = None
        # the build screen
        self.file_path = file_path
        self.ui = {"__fileDict": {}, "__fileDirectory": "", "__dataStruct": {}}
        self.disk = {UI_KEY: body_md5}
        if card_md5 is not None:
            self.disk[CARD_KEY] = card_md5
        self.ui_kit = ui_kit                 # base_site.ui sets data.ux_site_kit (a mod's old one does not)
        self.pending_click = False
        self.pending_press = False
        self.pending_release = False
        self.release_in = None               # a click's release, frames after its press
        self.draw_w = None                   # the card's drawWidth, when the screen lays it out otherwise
        if mod_ui_file:
            self.disk[MOD_UI] = "d41d8cd98f00b204e9800998ecf8427e"
        if ui_prior is not None:
            self.ui_file_ensure(UI_KEY)["__absolutePath"] = ui_prior
        self.body_compiles = body_compiles
        self.site = None
        self.popup = False
        self.enter_key = False
        self.hover_track = False             # the pointer is on the Track toggle (its GetHover())
        self.ux_site = {"focus": "", "enter_up": True}
        self.sounds = []
        self.drawn = None
        self.button_drawn = None
        self.toggle_drawn = None             # the Track toggle's ux_toggle_draw call: (x, y, on, label)
        self.toggle_lit = None               # its lit argument (the .ui passes GetHover())
        self.t_pending_press = False         # the same, for the Track toggle
        self.t_pending_release = False
        self.t_release_in = None
        self.no_toggle = no_toggle           # the game lacks ux_toggle_draw / ux_toggle_width
        self.quest_tracks = {}               # item -> [(quest id, count)]: what tracked quests need
        self.db = {}
        self.G = {}
        self._init_globals(base_lvl_max, status_arrays)
        if mod_enabled:
            self._boot_mod()

    # -- globals -----------------------------------------------------------------------------
    def _init_globals(self, base_lvl_max, status_arrays):
        G = self.G
        G["sk_k"] = list(SK_DEFAULT)
        G["sl_id"] = list(range(self.slots))
        G["sl_free"] = [0] * self.slots
        G["sl_base_id"] = [-1] * self.slots
        G["base_lvl"] = [0] * 13
        G["base_lvl_max"] = list(base_lvl_max or VANILLA_MAX)
        G["storage_slot_unlocked"] = 1.0
        if status_arrays:
            G["status_state_now"] = [1.0, 1.0, 1.0]
            G["status_f1"] = copy.deepcopy(STATUS_F1)
        G["chest_data"] = {"base_scav": dict(SCAV_VANILLA), "base_material_2": {"chance_uncommon": 50.0,
                           "chance_rare": 0.0, "chance_legendary": 0.0, "chance_epic": 0.0}}
        G["Mods_Data"] = {}
        G["ux_site"] = self.ux_site
        G["item_tracking_dict"] = {}
        G["__Mods_Context_Current"] = None
        if not self.no_bridge:
            G["__katspeak_get_gml_interface"] = GmlMethod(self._factory, "__katspeak_get_gml_interface")
        self._lista_craft()
        for name in self._fn_names():
            if name not in self.missing_fns and self.fns_in_globals:
                G[name] = GmlMethod(self.gml_fn(name), name)

    def _fn_names(self):
        return ["base_get_occupied", "crafting_material_count", "inventory_and_stash_remove_item",
                "crafting_remove_raw_materials", "inventory_add_item",
                "inventory_and_stash_get_total_of_item",
                "scr_increase_storage_slot", "base_component_to_name", "base_module_get_name",
                "scr_draw_text_with_box", "inventory_calculate_max_weight", "mods_api5_player_mod_sum",
                "__uiGlobal", "__uiFileEnsure", "uiLayerGetRoot", "ux_layer_live", "base_card_layout",
                "base_card_wrap_lines", "base_card_rows_height", "ux_mat_rects", "pda_wrap", "ux_cb_tr",
                "ux_base_level_short", "base_card_next_title", "ux_site_rect", "language_get_string",
                "ux_scr_key", "ux_ui_sound", "menu_text_width", "menu_keycap_width"] + \
            ([] if self.no_toggle else ["ux_toggle_draw", "ux_toggle_width"])

    # -- the build screen's game functions -----------------------------------------------------
    def gml_fn(self, name):
        return getattr(self, {"__uiGlobal": "ui_global", "__uiFileEnsure": "ui_file_ensure"}.get(name, name))

    def ui_global(self):
        return self.ui

    def ui_file_ensure(self, key):
        d = self.ui["__fileDict"]
        if not isinstance(d.get(key), dict):
            d[key] = {"__path": key, "__absolutePath": self.ui["__fileDirectory"] + key, "__hash": None,
                      "__function": None}
        return d[key]

    def uiLayerGetRoot(self, name):
        return {"layer": name} if self.site is not None and name == "base site layer" else None

    def ux_layer_live(self, name):
        return self.site is not None and name == "base site layer" and not self.popup

    def base_build_is_max_level(self, m):
        return self.G["base_lvl"][int(m)] >= self.G["base_lvl_max"][int(m)]

    def base_card_wrap_lines(self, lines, w):
        """@740: per line, pda_wrap(string(line), "font_munro_24", w), or [line] when that is empty."""
        assert isinstance(lines, list) and all(isinstance(x, str) for x in lines), lines
        out = []
        for x in lines:
            rows = self.pda_wrap(x, "font_munro_24", w) if x else []
            out.append(rows if rows else [x])
        return out

    def base_card_rows_height(self, rows, a, b):
        """@1056: 36 + 32 * (rows in the line - 1), per line from a to b."""
        return float(sum(36 + 32 * (len(rows[int(i)]) - 1) for i in range(int(a), int(b))))

    def ux_mat_rects(self, n, x, y, W, cols):
        cw = (W - 24.0 * (cols - 1)) / cols
        return [[x + (i % int(cols)) * (cw + 24.0), y + (i // int(cols)) * 72.0,
                 x + (i % int(cols)) * (cw + 24.0) + cw, y + (i // int(cols)) * 72.0 + 64.0] for i in range(int(n))]

    def pda_wrap(self, text, font, W):
        per = max(1, int(W // 12))
        return [text[i:i + per] for i in range(0, len(text), per)] or [""]

    def tr(self, key):
        return GAME_TEXT.get(self.language, EN).get(key, EN.get(key, key))

    def set_language(self, language):
        """The player picks a language in the settings: the event comes after the game's text is loaded."""
        self.language = language
        self.fire("language_changed", language)

    def item_name(self, item):
        name = self.G["item_data"].get(item, {}).get("basic", {}).get("name", "")
        return GAME_ITEMS.get(self.language, {}).get(item, name)

    def ux_cb_tr(self, key):
        return self.tr(key)

    def language_get_string(self, key):
        return self.tr(key)

    def ux_base_level_short(self, n):
        return self.tr("ui.ux_base_level_short").replace("[LEVEL]", gml_string(n))

    def base_card_next_title(self, x):
        return self.tr("ui.ux_base_next_level").replace("[LEVEL]", gml_string(x))

    def ux_site_rect(self, name):
        if name in ("site build", "site track"):
            # ux_site_build_width -> ux_site_build_module -> base_get_occupied(data.base_slot_selected)
            slot = self.ui["__dataStruct"].get("base_slot_selected")
            if not isinstance(slot, (int, float)) or slot < 0 or slot >= len(self.G["sl_base_id"]):
                raise UiFatal("Slot index invalid (%r): trace_error -> show_error" % (slot,))
        return list(SITE_RECTS[name])

    def ux_scr_key(self, k):
        return k == "enter" and self.enter_key

    def ux_ui_sound(self, name):
        self.sounds.append(name)

    def menu_text_width(self, text, font):
        return 16.0 * len(text)

    def menu_keycap_width(self, key, font):
        return 56.0

    def ux_toggle_width(self, label):
        return 84.0 + self.menu_text_width(label, "font_munro_32px")

    def ux_toggle_draw(self, x, y, on, label, lit):
        for v in (x, y):
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise UiFatal("ux_toggle_draw: a position is not a number")
        if not isinstance(label, str):
            raise UiFatal("ux_toggle_draw: the label is not a string")
        if not isinstance(on, (bool, int, float)) or not isinstance(lit, (bool, int, float)):
            raise UiFatal("ux_toggle_draw: on / lit is not a bool")
        self.toggle_drawn = (float(x), float(y), bool(on), label)
        self.toggle_lit = bool(lit)
        return x + 84.0 + self.menu_text_width(label, "font_munro_32px")

    def base_card_layout(self, m, W, pick):
        m = int(m)
        lvl, top = self.G["base_lvl"][m], self.G["base_lvl_max"][m]
        L = {"module": float(m), "width": W, "pick": pick, "name": "module %d" % m, "level": lvl,
             "line": {"name": "Module %d" % m, "level": "Lv %d" % lvl, "desc": "what it does"},
             "desc_rows": ["what it does"], "y_line": 24.0, "y_panels": 64.0,
             "mats": [], "oks": [], "rects": [], "short": "", "short_rows": [], "y_mats": 0.0}
        if lvl >= top:
            lines = ["bonus a", "bonus b"]
            rows = self.base_card_wrap_lines(lines, W)
            L.update(panels=[{"x": 0.0, "w": W, "title": "Now: Lv %d" % lvl, "lines": lines, "rows": rows,
                              "cols": 2.0}], panel_h=244.0, note={"text": self.tr("ui.base_max_level"), "col": 1.0},
                     y_note=328.0, height=400.0)
        else:
            cw = (W - 48) // 2
            L.update(panels=[{"x": 0.0, "w": cw, "title": "Now", "lines": [], "rows": [], "cols": 1.0},
                             {"x": W - cw, "w": cw, "title": "Next", "lines": [], "rows": [], "cols": 1.0}],
                     panel_h=244.0, note=None, y_note=0.0, height=500.0)
        return L

    # -- the player at the build screen ----------------------------------------------------------
    def open_site(self, slot):
        """base_site_open on slot: data.base_slot_selected, the layer, the body."""
        self.ui["__dataStruct"]["base_slot_selected"] = float(slot)
        self.site = {"slot": slot}
        self.popup = False
        self.pending_click = False
        self.pending_press = self.pending_release = False
        self.release_in = None
        self.t_pending_press = self.t_pending_release = False
        self.t_release_in = None
        self.ux_site = {"focus": "", "enter_up": False}
        self.G["ux_site"] = self.ux_site
        self._build_body()

    def close_site(self):
        self.site = None
        self.drawn = None
        self.button_drawn = None
        self.toggle_drawn = None
        self.pending_click = False
        self.pending_press = self.pending_release = False
        self.release_in = None
        self.t_pending_press = self.t_pending_release = False
        self.t_release_in = None

    def refresh_body(self):
        """UxSiteRefreshBody: the body is built again (a slot built or uninstalled meanwhile)."""
        self._build_body()

    def _build_body(self):
        s, d, G = self.site, self.ui["__dataStruct"], self.G
        slot = s["slot"]
        s.update(body="empty", module=None, card_layout=None, button=None)
        if G["sl_free"][slot] == 0:
            return
        m = int(G["sl_base_id"][slot])
        s["module"] = m
        path = self.ui_file_ensure(UI_KEY)["__absolutePath"]
        if path == UI_KEY:
            s["body"] = "vanilla"
            return
        if path != MOD_UI or MOD_UI not in self.disk:
            raise UiFatal("the build screen's body file %s cannot be read" % path)
        if not self.body_compiles:
            raise UiFatal("UI: the body file did not compile and built nothing")
        # ui/mr_site_built.ui, top level
        d["base_card_module"] = float(m)
        if d.get("mr_dead") is None:
            d["mr_dead"] = 1000.0
        rect = self.ux_site_rect("site build")
        cards = d.get("mr_cards")
        card = None
        if cards is not None and 0 <= m < len(cards):
            card = cards[m]
        if isinstance(card, dict) and card.get("mrRect") is not None:
            rect = card["mrRect"]
        trect = self.ux_site_rect("site track")     # the .ui's top level, before UxSiteKit()
        if isinstance(card, dict) and card.get("mrTrackRect") is not None:
            trect = card["mrTrackRect"]
        if not self.ui_kit:
            d["mr_body"] = 2.0                   # the old screen: base_card.ui's card, no button
            s["body"] = "nokit"
            return
        d["mr_body"] = 1.0
        s["body"] = "mod"
        s["button"] = {"rect": rect, "rev": -1.0, "label": "", "can": False, "visible": False, "rect_rev": -1.0,
                       "press_rev": -1.0, "captured": False}
        s["track"] = {"rect": trect, "rev": -1.0, "label": "", "on": False, "visible": False, "rect_rev": -1.0,
                      "press_rev": -1.0, "captured": False}

    def _mod_card(self, m):
        """The .ui's guards: the card the mod published for m, or None."""
        d = self.ui["__dataStruct"]
        cards = d.get("mr_cards")
        if cards is None or d.get("mr_dead") is None or d["mr_dead"] > 30 or m is None:
            return None
        if not isinstance(cards, list):
            raise UiFatal("mr_cards is not an array")
        if not 0 <= m < len(cards):
            return None
        e = cards[m]
        return e if isinstance(e, dict) else None

    def _ui_step(self):
        s = self.site
        if s is not None and not self.popup:
            # ux_site_step: Enter acting takes the latch down; Enter and Space up raise it again
            self.ux_site["enter_up"] = not self.enter_key
        if s is None or s["body"] != "mod":
            return
        d = self.ui["__dataStruct"]
        if d.get("mr_dead") is not None:          # the card's step
            d["mr_dead"] = d["mr_dead"] + 1
        b, m = s["button"], s["module"]            # the button's step
        e = self._mod_card(m)
        show = False
        if e is not None and e.get("mrWidth") == d.get("mr_seen_w") and self.base_build_is_max_level(m):
            show = True
            b["rev"], b["label"], b["can"] = e.get("mrRev"), e.get("mrLabel"), e.get("mrCan")
            if e.get("mrRev") != b["rect_rev"]:
                b["rect_rev"] = e.get("mrRev")
                if e.get("mrRect") is not None:
                    r = e["mrRect"]
                    if not isinstance(r, list) or len(r) != 4 or not all(isinstance(x, (int, float)) for x in r):
                        raise UiFatal("the button's box is not four numbers")
                    b["rect"] = list(r)
        if b["visible"] and not show:
            b["captured"] = False                # the visible setter lets go of the capture (no click)
        b["visible"] = show
        t = s["track"]                             # the Track toggle's step
        show = False
        if e is not None and d.get("mr_track_draw") is not None and e.get("mrWidth") == d.get("mr_seen_w") \
                and self.base_build_is_max_level(m) and e.get("mrTrackRect") is not None:
            show = True
            t["rev"], t["label"] = e.get("mrRev"), e.get("mrTrackLabel")
            if e.get("mrRev") != t["rect_rev"]:
                t["rect_rev"] = e.get("mrRev")
                r = e["mrTrackRect"]
                if not isinstance(r, list) or len(r) != 4 or not all(isinstance(x, (int, float)) for x in r):
                    raise UiFatal("the Track toggle's box is not four numbers")
                t["rect"] = list(r)
            t["on"] = False
            tr = d.get("mr_tracked")
            if tr is not None:
                if not isinstance(tr, list):
                    raise UiFatal("mr_tracked is not an array")
                if m < len(tr) and tr[m] == True:  # noqa: E712 (GML: tr[m] == true)
                    t["on"] = True
        if t["visible"] and not show:
            t["captured"] = False
        t["visible"] = show
        # GetHover(): a popup over the screen takes the pointer (uiInputButtonClearAll clears covered hover)
        d["mr_track_hover"] = t["rev"] if (show and self.hover_track and not self.popup) else -1.0

    def _ui_draw(self):
        s = self.site
        self.drawn = None
        self.button_drawn = None
        self.toggle_drawn = None
        self.toggle_lit = None
        if s is None or s["body"] == "empty":
            return
        W = self.draw_w if self.draw_w is not None else SITE_RECTS["card built"][2] - SITE_RECTS["card built"][0]
        m = s["module"]
        if s["body"] in ("vanilla", "nokit"):
            if s["card_layout"] is None:             # base_card.ui: laid out once, drawn every frame
                s["card_layout"] = self.base_card_layout(m, W, False)
            self.base_card_draw(s["card_layout"])
            self.drawn = ("vanilla", s["card_layout"])
            return
        d = self.ui["__dataStruct"]
        d["mr_body"] = 1.0
        d["mr_seen"] = float(m)
        d["mr_seen_w"] = W
        lay, kind, drawn_rev = None, "vanilla", -1.0
        e = self._mod_card(m)
        if e is not None and e.get("mrWidth") == W and self.base_build_is_max_level(m):
            lay = e.get("mrLayout")
            drawn_rev = e.get("mrRev")
        if isinstance(lay, dict):
            kind = "mod"
        else:
            drawn_rev = -1.0
            if s["card_layout"] is None:
                s["card_layout"] = self.base_card_layout(m, W, False)
            lay = s["card_layout"]
        d["mr_drawn"] = drawn_rev
        self.base_card_draw(lay)
        self.drawn = (kind, lay)
        b = s["button"]
        if b["visible"]:
            if not isinstance(b["label"], str) or not isinstance(b["can"], bool):
                raise UiFatal("the button's label or state has the wrong type")
            self.button_drawn = (b["label"], b["can"])
        t = s["track"]
        if t["visible"]:
            td = d.get("mr_track_draw")
            if td is not None:
                if not isinstance(td, GmlMethod):
                    raise UiFatal("mr_track_draw is not a function")
                r = t["rect"]
                td.fn(r[0] + 8, (r[1] + r[3]) / 2, t["on"], t["label"], self.hover_track and not self.popup)

    def base_card_draw(self, L):
        """What gml_Script_base_card_draw reads; a missing field or a wrong type stops the game."""
        def need(o, k, kind):
            if not isinstance(o, dict) or k not in o or not isinstance(o[k], kind):
                raise UiFatal("base_card_draw: %s missing or not %s" % (k, kind))
            return o[k]
        num, arr = (int, float), list
        for k in ("width", "y_line", "y_panels", "panel_h"):
            need(L, k, num)
        need(L, "module", num)
        need(L, "desc_rows", arr)
        line = need(L, "line", dict)
        need(line, "name", str)
        need(line, "level", str)
        for p in need(L, "panels", arr):
            for k in ("x", "w", "cols"):
                need(p, k, num)
            need(p, "title", str)
            need(p, "lines", arr)
            for r in need(p, "rows", arr):
                if not isinstance(r, list) or not all(isinstance(x, str) for x in r):
                    raise UiFatal("base_card_draw: a panel row is not an array of strings")
        note = L.get("note")
        if note is not None:
            need(note, "text", str)
            need(note, "col", num)
            need(L, "y_note", num)
            return
        mats = need(L, "mats", arr)
        oks = need(L, "oks", arr)
        rects = need(L, "rects", arr)
        if len(oks) != len(mats) or len(rects) < len(mats):
            raise UiFatal("base_card_draw: mats, oks and rects do not line up")
        for mt in mats:
            need(mt, "item", str)
            need(mt, "have", num)
            need(mt, "need", num)
        need(L, "y_mats", num)
        need(L, "short", str)
        for r in need(L, "short_rows", arr):
            if not isinstance(r, str):
                raise UiFatal("base_card_draw: a short row is not a string")

    def click_upgrade(self):
        """A click (or the pad's A) on the mod's Upgrade button, in the next frame's Step: its handler runs
        before the elements' steps (uiInputButtonClick, then __Step), with the revision the button copied
        in the frame before. False when the button is not there now."""
        s = self.site
        if s is None or s["body"] != "mod" or not s["button"]["visible"]:
            return False
        self.pending_press = True                # the mouse goes down this frame, up the next
        self.release_in = 1
        return True

    def press_upgrade(self):
        """The mouse goes down on the button (it captures it): the press handler, next frame."""
        s = self.site
        if s is None or s["body"] != "mod" or not s["button"]["visible"]:
            return False
        self.pending_press = True
        return True

    def release_upgrade(self):
        """The mouse comes up on the captured button: its click handler, next frame."""
        self.pending_release = True

    def click_track(self):
        """A click on the Track toggle (press this frame, release the next), as click_upgrade."""
        s = self.site
        if s is None or s["body"] != "mod" or not s["track"]["visible"]:
            return False
        self.t_pending_press = True
        self.t_release_in = 1
        return True

    def press_track(self):
        s = self.site
        if s is None or s["body"] != "mod" or not s["track"]["visible"]:
            return False
        self.t_pending_press = True
        return True

    def release_track(self):
        self.t_pending_release = True

    def _ui_input(self):
        self._ui_input_track()
        self._ui_input_upgrade()

    def _ui_input_track(self):
        s = self.site
        press, release = self.t_pending_press, self.t_pending_release
        self.t_pending_press = self.t_pending_release = False
        if self.t_release_in is not None and not press:
            if self.t_release_in <= 1:
                release, self.t_release_in = True, None
            else:
                self.t_release_in -= 1
        if s is None or s["body"] != "mod":
            return
        t = s["track"]
        if self.popup:
            t["captured"] = False
            return
        if press and t["visible"]:
            t["press_rev"] = t["rev"]               # press = fn: mrPressRev = mrRev
            t["captured"] = True
        if release:
            if t["captured"] and t["visible"] and t["rev"] == t["press_rev"]:
                self.ui["__dataStruct"]["mr_track"] = t["rev"]
            t["captured"] = False

    def _ui_input_upgrade(self):
        """ui_handle_input, then the onion's input pass: a press captures the button; a release clicks it only
        while it still holds the capture. Hiding the button or a popup on top lets go of the capture."""
        s = self.site
        press, release = self.pending_press, self.pending_release
        self.pending_press = self.pending_release = False
        if self.release_in is not None and not press:
            if self.release_in <= 1:
                release, self.release_in = True, None
            else:
                self.release_in -= 1
        if s is None or s["body"] != "mod":
            return
        b = s["button"]
        if self.popup:
            b["captured"] = False
            return
        if press and b["visible"]:
            b["press_rev"] = b["rev"]               # press = fn: mrPressRev = mrRev
            b["captured"] = True
        if release:
            if b["captured"] and b["visible"] and b["rev"] == b["press_rev"]:
                self.ui["__dataStruct"]["mr_buy"] = b["rev"]
            b["captured"] = False

    def _lista_craft(self):
        """global.craft_* and item_data: ordinary recipes, then a kit recipe per module and level."""
        G = self.G
        items = {m: {"basic": {"category": "material", "name": m.replace("_", " ").title()}} for m in MATERIALS}
        types, gets, reqs, reqns = [], [], [], []
        # an ordinary craft first (type 1), with a material list the mod must not take as a kit
        types.append(1.0)
        gets.append("bandage")
        reqs.append(["scrap_metal", "", ""])
        reqns.append([1.0, 0.0, 0.0])
        items["bandage"] = {"basic": {"category": "medical", "name": "Bandage"}}
        for m in range(1, 13):
            for lvl_req in range(0, VANILLA_MAX[m]):
                if m in self.no_recipes and lvl_req == VANILLA_MAX[m] - 1:
                    continue
                kit = "kit_%s_%d" % (COMPONENT[m], lvl_req + 1)
                items[kit] = {"basic": {"category": "upgrade_base_kit", "name": kit_name(m, lvl_req + 1)},
                              "base_upgrade": {"id": COMPONENT[m], "lvl_req": float(lvl_req)}}
                mats = recipe_materials(m, lvl_req)
                types.append(6.0 + (m + lvl_req) % 3)
                gets.append(kit)
                reqs.append([x[0] for x in mats] + [""])
                reqns.append([float(x[1]) for x in mats] + [0.0])
        G["craft_type"], G["craft_get"], G["craft_req"], G["craft_req_n"] = types, gets, reqs, reqns
        G["item_data"] = items

    # -- the game's functions ------------------------------------------------------------------
    def base_get_occupied(self, slot):
        slot = int(slot)
        if slot < 0 or slot >= len(self.G["sl_free"]):
            raise GmlError("base_get_occupied: slot %s out of range" % slot)
        return self.G["sl_free"][slot] == 2

    def crafting_material_count(self, item):
        return float(self.items.get(item, 0) + self.cased.get(item, 0))

    def inventory_and_stash_get_total_of_item(self, item):   # gear and quick slots too (@4-40)
        return self.crafting_material_count(item) + self.gear.get(item, 0)

    def _from_cases(self, item, qty):
        if item in self.stuck:
            return 0
        t = min(self.cased.get(item, 0), int(qty))
        if t > 0:
            self.cased[item] -= t
        return max(t, 0)

    def crafting_remove_raw_materials(self, recipe):
        items, counts = recipe["crafting_items_array"], recipe["crafting_item_quantity_array"]
        self.recipe_calls.append(list(zip(items, counts)))
        for item, qty in zip(items, counts):
            if isinstance(item, str) and qty > 0:
                if self.case_hook == "recipe":
                    qty -= self._from_cases(item, qty)
                    if qty <= 0:
                        continue
                self.inventory_and_stash_remove_item(item, qty, True)

    def inventory_add_item(self, item, qty, *rest):
        if self.quick_room.get(item):        # it tops up stacks on quick slots as well (@752-1036)
            t = min(self.quick_room[item], int(qty))
            self.quick_room[item] -= t
            self.gear[item] = self.gear.get(item, 0) + t
            qty -= t
        fits = int(qty) if self.bag_room is None else min(int(qty), self.bag_room)
        if self.bag_room is not None:
            self.bag_room -= fits
        self.items[item] = self.items.get(item, 0) + fits
        if qty > fits:
            self.floor[item] = self.floor.get(item, 0) + int(qty) - fits
        return True

    def inventory_and_stash_remove_item(self, item, qty, skip_gear=False):
        removed = self._remove(item, qty, skip_gear)
        if self.case_hook == "remove":
            removed += self._from_cases(item, int(qty) - removed)
        if self.rebate and removed > 0:     # another mod's item_removed listener gives one back
            self.items[item] = self.items.get(item, 0) + 1
        if not self.removal_answers:
            return None
        return removed >= int(qty)

    def _remove(self, item, qty, skip_gear):
        left = int(qty)
        if self.short_removal:
            left -= 1
        start = left
        if not skip_gear:   # the bag is walked first, gear and quick slots included
            g = self.gear.get(item, 0)
            t = min(g, left)
            self.gear[item] = g - t
            left -= t
        have = self.items.get(item, 0)
        t = min(have, left)
        self.items[item] = have - t
        left -= t
        return start - left

    def scr_increase_storage_slot(self, n):
        self.G["storage_slot_unlocked"] += n
        self.db["storage_slot_now"] = self.G["storage_slot_unlocked"]

    def base_component_to_name(self, m):
        return COMPONENT[int(m)]

    def base_module_get_name(self, m):
        return GAME_MODULES.get(self.language, DISPLAY)[int(m)]

    def scr_draw_text_with_box(self, text, *rest):
        self.toasts.append(text)

    # -- the controller and the player --------------------------------------------------------
    def lista_skill_factor(self):
        G = self.G
        sk = G["sk_k"]
        for i in range(SK_LEN):
            sk[i] = SK_DEFAULT[i]
        for i in range(len(G["sl_id"])):
            bid = G["sl_base_id"][i]
            if bid != -1 and self.base_get_occupied(i):
                lvl = G["base_lvl"][int(bid)]
                for idx, op, v in LSF.get(str(int(bid)), {}).get(str(int(lvl)), []):
                    if op == "+=":
                        sk[idx] = sk[idx] + v
                    else:
                        sk[idx] = v

    def controller_begin(self):
        self.lista_skill_factor()
        G = self.G
        sk = G["sk_k"]
        if "status_state_now" in G:
            for oo in range(3):
                s = int(G["status_state_now"][oo])
                t = STATUS_TARGETS[oo]
                if s == 0:
                    sk[t] = sk[t] + G["status_f1"][oo][0] * sk[72]
                elif 2 <= s <= 4:
                    sk[t] = sk[t] + G["status_f1"][oo][s] * sk[73]
        if self.player is not None:   # with(player) in the move state: every 30 frames
            self.weight_timer += 1
            if self.weight_timer >= 30:
                self.weight_timer = 0
                self.inventory_check_weight()

    def inventory_calculate_max_weight(self, backpack):
        return BASE_CARRY + (backpack or 0.0) + self.G["sk_k"][1]

    def mods_api5_player_mod_sum(self, stat):
        return float(sum(v for (st, v) in self.modifiers.values() if st == stat))

    def inventory_check_weight(self):
        if self.player is not None:
            self.player["max_weight"] = max(self.inventory_calculate_max_weight(self.player["backpack_now"])
                                            + self.mods_api5_player_mod_sum("carry_weight"), 0.0)

    def helpers(self):
        return [i for i in self.instances if i["object"] in self.mod_object_types]

    def _perform(self, ev, obj="obj_player", inst=None):
        """mods_object_perform_callback: the mod's entry is the context; errors are caught."""
        for fn in list(self.obj_scripts.get((obj, ev), [])):
            prior = self.G["__Mods_Context_Current"]
            self.G["__Mods_Context_Current"] = self._entry()
            try:
                self.env.call(fn, self.player if inst is None else inst)
            except (catspeak.CatspeakError, GmlError) as exc:
                self.code_failures.append("%s: %s" % (ev, exc))
            finally:
                self.G["__Mods_Context_Current"] = prior

    def active(self, inst):
        if inst is self.player and inst is not None:
            return True
        return any(x is inst for x in self.instances) and not inst.get("deactivated")

    def _cull(self):
        """instance_deactivate_region around the view (raids): mod objects far from the player stop."""
        if self.cull_all:   # a test hook: every helper is switched off at the end of each frame
            for i in self.helpers():
                i["deactivated"] = True
            return
        if self.room != "r_raid" or not self.cull or self.player is None:
            return
        px, py = self.player["x"], self.player["y"]
        for i in self.helpers():
            i["deactivated"] = abs(i["x"] - px) > 480 or abs(i["y"] - py) > 270

    def step(self, n=1):
        for _ in range(n):
            self.frame += 1
            if self.player is None:
                self.controller_begin()
                continue
            helpers = [i for i in self.helpers() if self.active(i)]  # made this frame: from the next one
            for who in self.orders.get(self.room, HUB_ORDER):
                if who == "controller":
                    self.controller_begin()
                elif who == "player":
                    self._perform("step_begin_event")
                else:
                    for h in helpers:
                        if self.active(h):
                            self._perform("step_begin_event", h["object"], h)
            self.seen = list(self.G["sk_k"])   # what player_step_personal_stats and co. read
            self.jogger_limit = self.inventory_calculate_max_weight(self.player["backpack_now"])
            self._perform("step_normal_event")
            self._ui_input()
            self._ui_step()
            self._ui_draw()
            self.enter_key = False             # keyboard_check_pressed: one frame
            self._cull()

    # -- tracking -------------------------------------------------------------------------------
    def tracking_reset(self):
        """item_tracking_reset: a new dict; the tracked quests' items, then each tracked kit's materials."""
        d = {}
        for item, lst in self.quest_tracks.items():
            for qid, n in lst:
                d.setdefault(item, []).append({"track_type": TRACK_QUEST, "questid": qid, "item_req": item,
                                               "item_req_n": float(n)})
        G = self.G
        for key in (self.db.get("tracking") or {}):
            kit, nth = key, 0
            if "#" in key:                             # "x#n": the (n+1)-th recipe that makes x
                kit, rest = key.split("#", 1)
                digits = "".join(c for c in rest if c.isdigit())
                if digits:
                    nth = int(digits)
            hits = [j for j, g in enumerate(G["craft_get"]) if g == kit]
            if nth >= len(hits):
                continue                               # "Warning! Item ... not in crafting data"
            r = hits[nth]
            for mat, n in zip(G["craft_req"][r], G["craft_req_n"][r]):
                if isinstance(mat, str) and mat in G["item_data"]:
                    d.setdefault(mat, []).append({"track_type": TRACK_CRAFT, "item_get": kit, "item_req": mat,
                                                  "item_req_n": n})
        G["item_tracking_dict"] = d

    def vanilla_track(self, kit, on):
        """item_set_tracking_materials (the bench's or the build screen's own Track): the save, then a reset."""
        t = self.db.setdefault("tracking", {})
        if on:
            t[kit] = True
        else:
            t.pop(kit, None)
        self.tracking_reset()

    def base_tracking_prune(self):
        """base_load: tracked kits whose level is built go (keys without "#")."""
        t = self.db.get("tracking") or {}
        for kit in list(t):
            if "#" in kit:
                continue
            up = self.G["item_data"].get(kit, {}).get("base_upgrade")
            if not up or up.get("id") not in COMPONENT:
                continue                               # not a module kit the game knows (@5208-5304)
            m = COMPONENT.index(up["id"])
            if up["lvl_req"] < self.G["base_lvl"][m]:
                t.pop(kit)

    def is_tracked(self, item):
        """item_is_tracked: the marks in loot, the bag and the stash."""
        return item in self.G["item_tracking_dict"]

    def _tracked_array(self, item):
        d = self.G["item_tracking_dict"]
        if not isinstance(d, dict):
            raise UiFatal("item_tracking_dict is not a struct")
        if item not in d:
            return []
        arr = d[item]
        if not isinstance(arr, list):
            raise UiFatal("item_tracking_dict[%s] is not an array" % item)
        return arr

    def _field(self, t, k, kinds):
        if k not in t:
            raise UiFatal("tracking entry: %s not set before reading it" % k)
        if not isinstance(t[k], kinds) or isinstance(t[k], bool):
            raise UiFatal("tracking entry: %s has the wrong type (%r)" % (k, t[k]))
        return t[k]

    def tracked_lines(self, item):
        """ui_inventory_tooltip_tracked_lines: one line per crafted item or quest; above 6, five and "... +n"."""
        info, keys = {}, []
        for t in self._tracked_array(item):
            if not isinstance(t, dict):
                continue
            craft = self._field(t, "track_type", str) == TRACK_CRAFT
            if craft:
                src = self._field(t, "item_get", str)
                if src not in self.G["item_data"]:
                    raise UiFatal("item_get_name: no item %s" % src)
                key = "c " + self.G["item_data"][src]["basic"]["name"]
            else:
                src = self._field(t, "questid", (str, int, float))
                key = "q " + gml_string(src)
            n = self._field(t, "item_req_n", (int, float))
            if key not in info:
                keys.append(key)
                info[key] = {"craft": craft, "target": src, "lo": n, "hi": n}
            else:
                info[key]["lo"] = min(n, info[key]["lo"])
                info[key]["hi"] = max(n, info[key]["hi"])
        out = []
        shown = 5 if len(keys) > 6 else len(keys)
        for key in keys[:shown]:
            e = info[key]
            amount = gml_string(e["lo"]) if e["lo"] == e["hi"] else gml_string(e["lo"]) + "-" + gml_string(e["hi"])
            if e["craft"]:
                out.append(EN["item.needed_x_item_to_craft"].replace("[AMOUNT_REQUIRED]", amount).replace(
                    "[ITEM_NAME]", self.G["item_data"][e["target"]]["basic"]["name"]))
            else:
                out.append(EN["quest.item.needed_x_for_quest"].replace("[AMOUNT_REQUIRED]", amount).replace(
                    "[QUEST_NAME]", gml_string(e["target"])))
        if len(keys) > shown:
            out.append("... +" + gml_string(float(len(keys) - shown)))
        return out

    def item_get_tracked(self, item):
        """Mod API ItemGetTracked: [{kind, makes / quest, need}]."""
        out = []
        for t in self._tracked_array(item):
            if not isinstance(t, dict):
                continue
            kind = t.get("track_type")                 # struct_get_from_hash: undefined when missing
            if kind == TRACK_QUEST:
                out.append({"kind": "quest", "quest": t["questid"], "need": t["item_req_n"]})
            elif kind == TRACK_CRAFT:
                out.append({"kind": "craft", "makes": self._field(t, "item_get", str),
                            "need": self._field(t, "item_req_n", (int, float))})
        return out

    # -- rooms, saves, base -------------------------------------------------------------------
    def _entry(self):
        return self.G["Mods_Data"].setdefault(self.registry_key, {
            "enabled": True, "mod_name": self.registry_key, "mod_id": MOD_ID, "event_functions": {},
            "file_path": self.file_path})

    def fire(self, event, *args):
        fn = self.events.get(event)
        if fn is None:
            return
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.call(fn, *args)
        except (catspeak.CatspeakError, GmlError) as exc:
            self.code_failures.append("%s: %s" % (event, exc))
        finally:
            self.G["__Mods_Context_Current"] = prior

    def _enter(self, room):
        self.floor = {}                      # obj_controller Create clears "all loot" (@728-740)
        self.room = room
        self.interact = {}
        self.instances = []
        if room == "r_hub":
            for s in range(self.slots):
                x, y = SLOT_XY[s]
                self.instances.append({"object": "obj_base_parent", "x": float(x), "y": float(y), "slot": float(s)})
            if self.chest_reload:
                self.G["chest_data"]["base_scav"] = dict(SCAV_VANILLA)
        if room != "r_main_menu":
            self.tracking_reset()                # obj_controller (not persistent) Create -> quest_load
            self.player = {"object": "obj_player", "x": 600.0, "y": 900.0, "max_weight": 0.0,
                           "backpack_now": 0.0}
            self.weight_timer = 0
            self.inventory_check_weight()
            self.fire("player_spawn")
            if room == "r_hub":
                self.fire("enter_hub")
        else:
            self.player = None
        self.step(2)

    def new_game(self, name, levels=None, installed=None, items=None, pages=1):
        """levels: {module: level}; installed: {slot: module} (slot 0 holds Storage in the game)."""
        self.save_name = name
        self.db = {}
        self.quest_tracks = {}
        self.files = {}
        G = self.G
        G["base_lvl"] = [0] * 13
        G["sl_base_id"] = [-1] * self.slots
        G["sl_free"] = [0] * self.slots
        for m, lv in (levels or {}).items():
            G["base_lvl"][m] = float(lv)
        for s, m in (installed or {}).items():
            G["sl_base_id"][s] = float(m)
            G["sl_free"][s] = 2.0
        G["storage_slot_unlocked"] = float(pages)
        self.items = dict(items or {})
        self._enter("r_hub")

    def save(self):
        self.saves[self.save_name] = copy.deepcopy({"files": self.files, "db": self.db, "quests": self.quest_tracks, "G": {
            k: self.G[k] for k in ("base_lvl", "sl_base_id", "sl_free", "storage_slot_unlocked")}, "items": self.items})

    def load(self, name):
        s = copy.deepcopy(self.saves[name])
        self.save_name = name
        self.files, self.db, self.items = s["files"], s["db"], s["items"]
        self.quest_tracks = s.get("quests", {})
        self.G.update(s["G"])
        self.base_tracking_prune()
        self.tracking_reset()
        self._enter("r_hub")

    def raid(self, frames=5):
        self.save()
        self._enter("r_raid")
        self.step(frames)

    def back_to_hub(self):
        self._enter("r_hub")

    def to_menu(self):
        self._enter("r_main_menu")

    def install(self, m, slot):
        G = self.G
        if G["base_lvl"][m] <= 0:
            G["base_lvl"][m] = 1.0
        G["sl_base_id"][slot] = float(m)
        G["sl_free"][slot] = 2.0
        self.fire("base_module_built", float(m), float(slot), G["base_lvl"][m])

    def uninstall(self, slot):
        G = self.G
        m = G["sl_base_id"][slot]
        G["sl_base_id"][slot] = -1.0
        G["sl_free"][slot] = 0.0
        self.fire("base_module_uninstalled", m, float(slot), G["base_lvl"][int(m)])

    def reload_mods(self):
        """A menu-driven mod refresh: a new runtime; the room and the player stay; no room event fires.
        What mods added (rows, modifiers, objects and their instances) is removed."""
        self.fire("mod_unload")
        self.interact = {}
        self.obj_scripts = {}
        self.modifiers = {}
        self.inventory_check_weight()
        self.instances = [i for i in self.instances if i["object"] not in self.mod_object_types]
        self.mod_object_types = {}
        self._boot_mod()

    # -- the [F] rows ---------------------------------------------------------------------------
    def rows(self):
        return {k: v[3] for k, v in self.interact.items()}

    def press(self, iid):
        x, y, r, label, fn = self.interact[iid]
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.call(fn, iid, self.player)
        finally:
            self.G["__Mods_Context_Current"] = prior

    # -- the GML interface ----------------------------------------------------------------------
    object_names = ["obj_base_parent", "obj_player", "obj_controller"]

    def _factory(self):
        g, G = self, self.G
        assert G.get("is_vec3", None) is not None and G.get("is_vec4", None) is not None
        scripts = [n for n in self._fn_names() if n not in self.missing_fns]

        def asset_get_index(name):
            if name in g.object_names:
                return g.object_names.index(name)
            if name in scripts:
                return 100 + scripts.index(name)
            return -1

        def method(_self, idx):
            name = scripts[int(idx) - 100]
            return GmlMethod(g.gml_fn(name), name)

        def array_set(arr, i, v):
            arr[int(i)] = v

        def inst_of(o):
            return [i for i in g.instances if i["object"] == g.object_names[int(o)]]

        def vsget(s, k):
            if not isinstance(s, dict):
                raise GmlError("variable_struct_get on a non-struct")
            return s.get(k)

        def vset(inst, k, v):
            inst[k] = v

        api = {
            "variable_global_get": lambda n: G.get(n),
            "instance_exists": lambda inst: (g.player is not None) if isinstance(inst, (int, float)) and
                               g.object_names[int(inst)] == "obj_controller" else (isinstance(inst, dict) and g.active(inst)),
            "variable_instance_set": vset,
            "asset_get_index": asset_get_index,
            "method": method,
            "is_method": lambda v: isinstance(v, GmlMethod),
            "is_array": lambda v: isinstance(v, list),
            "is_real": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "is_struct": lambda v: isinstance(v, dict),
            "array_length": lambda a: len(a),
            "array_set": array_set,
            "instance_number": lambda o: len(inst_of(o)),
            "instance_find": lambda o, n: inst_of(o)[int(n)],
            "variable_instance_get": lambda inst, k: inst.get(k),
            "variable_struct_get": vsget,
            "file_exists": lambda path: path in g.disk,
            "md5_file": lambda path: g.disk[path].upper() if path in g.disk else -1,
            "string_lower": lambda t: t.lower(),
            "is_string": lambda v: isinstance(v, str),
        }
        return catspeak.CatStruct({k: (lambda f: (lambda env, *a: _cat(f(*a))))(f) for k, f in api.items()})

    # -- Mod API builtins -----------------------------------------------------------------------
    def builtins(self):
        g = self

        def struct_of(s):
            return g.G if s == -5 else s

        def log(env, text):
            ctx = g.G.get("__Mods_Context_Current")
            if isinstance(ctx, dict) and "mod_id" not in ctx:
                raise RuntimeError("ModLog: the current mod context has no mod_id")
            g.logs.append(str(text))

        def script_get(env, name):
            ctx = g.G.get("__Mods_Context_Current")
            scripts = ctx.get("scripts") if isinstance(ctx, dict) else None
            scripts = struct_of(scripts) if scripts is not None else {}
            return scripts.get(name)

        def event_assign(env, ev, fn):
            g.events[ev] = fn
            g._entry()["event_functions"][ev] = fn

        def chest_set(env, cid, unc, rare, leg, epic):
            c = g.G["chest_data"].get(cid)
            if c is not None:
                c.update(chance_uncommon=unc, chance_rare=rare, chance_legendary=leg, chance_epic=epic)

        def file_read(env, key, default):
            return g.files.get(key, default) if g.files is not None else default

        def file_write(env, key, value):
            g.files[key] = value

        def interact_add(env, iid, x, y, r, label, fn):
            assert 4 <= r <= 256
            assert len(g.interact) < 64 or iid in g.interact
            g.interact[iid] = (x, y, r, label, fn)

        def interact_remove(env, iid):
            g.interact.pop(iid, None)

        def string(env, v):
            if isinstance(v, float):
                return str(int(v)) if v == int(v) else repr(v)
            return str(v)

        def string_copy(env, text, index, count):
            i = int(index) - 1
            return text[i:i + int(count)]

        def num(f):
            return lambda env, *a: float(f(*a))

        def obj_create(env, oid):
            assert oid not in g.mod_object_types
            g.mod_object_types[oid] = "obj_mod_generic"

        def obj_add_script(env, oid, ev, fn):
            assert oid == "obj_player" or oid in g.mod_object_types, oid
            g.obj_scripts.setdefault((oid, ev), []).append(fn)

        def obj_spawn(env, oid, x, y):
            if oid not in g.mod_object_types:
                return None
            inst = {"object": oid, "x": float(x), "y": float(y)}
            g.instances.append(inst)
            return inst if g.spawn_returns else None

        def modifier_add(env, mid, stat, value):
            assert stat in ("walk_speed", "carry_weight", "stamina_max", "hp_max")
            g.modifiers[mid] = (stat, max(-500.0, min(500.0, value)))
            if stat == "carry_weight":
                g.inventory_check_weight()
            return True

        def modifier_remove(env, mid):
            had = g.modifiers.pop(mid, None)
            if had is not None and had[0] == "carry_weight":
                g.inventory_check_weight()
            return had is not None

        return {
            "ModLog": log,
            "ShowDebugMessage": lambda env, t: g.debug.append(t),
            "StructExists": lambda env, s, k: k in struct_of(s),
            "StructGet": lambda env, s, k: s.get(k) if isinstance(s, dict) else None,
            "StructSet": lambda env, s, k, v: struct_of(s).__setitem__(k, v),
            "StructRemove": lambda env, s, k: struct_of(s).pop(k, None) and None,
            "StructGetNames": lambda env, s: list(struct_of(s).keys()),
            "ScriptGet": script_get,
            "IsStruct": lambda env, v: isinstance(v, dict),
            "IsNumber": lambda env, v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "IsString": lambda env, v: isinstance(v, str),
            "ArrayLength": lambda env, a: float(len(a)),
            "ArrayPush": lambda env, a, *v: a.extend(v),
            "ArrayContains": lambda env, a, v: v in a,
            "String": string,
            "StringLength": lambda env, t: float(len(t)),
            "StringCopy": string_copy,
            "StringReplace": lambda env, t, a, b: t.replace(a, b, 1),
            "Power": num(lambda a, b: a ** b),
            "Ceil": num(lambda a: -(-a // 1)),
            "Floor": num(lambda a: a // 1),
            "Round": num(lambda a: float(round(a))),
            "Min": num(min),
            "Max": num(max),
            "GameIsInHub": lambda env: g.room == "r_hub",
            "InventoryGetItems": lambda env: [{"item": i, "quantity": float(q), "placement": "quick slot 1"}
                                              for i, q in g.gear.items() if q],
            "StashPageCount": lambda env: g.G["storage_slot_unlocked"],
            "StashGetPage": lambda env, p: [{"item": i, "quantity": float(q)} for i, q in g.items.items()
                                            if q and p == 0],
            "ItemGetName": lambda env, i: g.item_name(i),
            "ChestSetItemDropChance": chest_set,
            "InteractableAdd": interact_add,
            "InteractableRemove": interact_remove,
            "EventAssignFunction": event_assign,
            "ObjectAddScript": obj_add_script,
            "ObjectExists": lambda env, oid: oid in g.mod_object_types,
            "ObjectCreate": obj_create,
            "ObjectSetType": lambda env, oid, t: g.mod_object_types.__setitem__(oid, t),
            "ObjectSpawn": obj_spawn,
            "PlayerAddModifier": modifier_add,
            "PlayerRemoveModifier": modifier_remove,
            "FileDataRead": file_read,
            "FileDataWrite": file_write,
            "LanguageGetCurrent": lambda env: g.language,
            "LanguageAddStrings": lambda env, lang, path: g.lang.append((lang, path)),
        }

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

    def teleport(self, x, y):
        self.player["x"], self.player["y"] = float(x), float(y)

    def mod(self, name):
        """A mod global, for the tests."""
        return self.env.globals[name]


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


def vanilla_sk(levels, installed, status=(1, 1, 1)):
    """sk_k with no mod: a separate Game, same base."""
    g = Game(mod_enabled=False)
    g.G["base_lvl"] = [0.0] * 13
    for m, lv in levels.items():
        g.G["base_lvl"][m] = float(lv)
    for s, m in installed.items():
        g.G["sl_base_id"][s] = float(m)
        g.G["sl_free"][s] = 2.0
    g.G["status_state_now"] = [float(x) for x in status]
    g.controller_begin()
    return list(g.G["sk_k"])
