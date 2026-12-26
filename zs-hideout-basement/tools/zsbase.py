"""Offline mock of the parts of ZERO Sievert 1.5.1 that the Basement Slots mod touches.

It runs the mod's real init.script (through tools/catspeak.py) against a Python model of:
  * the base-slot globals and scripts, written after the game's bytecode (VM/data.win):
      lista_base   writes sl_id/sl_free/sl_base_id[0..6] IN PLACE, then base_load()
      base_load    for i < len(sl_id): sl_base_id[i] = db "Base slot"[i] (default -1),
                   sl_free[i] = db "Base slot occupato"[i] (default 0); slot 0 forced to Storage;
                   a slot that is not occupied by a known module is reset to free
      base_reset   for i < len(base_id) (13): base_lvl/sl_base_id/sl_free[i] reset; Bed in slot 2
      scr_save_skill_and_base   writes every i < len(sl_id)
      getters      slot < 0 or >= len(sl_base_id) -> trace_error -> show_error(abort): GameAbort
      obj_base_parent   Create: slot = -1, alarm0 = 1, a build site that copies its parent's slot
                   Alarm0 (and base_slots_rebuild): reads sl_base_id[slot] with the bound check
                   build site Step: every 30 frames base_get_free(slot)
  * the undocumented GML interface (__katspeak_get_gml_interface) and global access through -(5)
  * the documented Mod API calls the mod uses (tiles, solids, lights, [F] rows, FileData, events).

This proves the mod's OWN logic (order, re-entry, reloads, dedupe, the new-game leak, fallbacks)
against that model. It does not prove the model matches the game: only a run in the game does.
"""

from __future__ import annotations

import copy
import os

import catspeak

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_DIR = os.path.join(os.path.dirname(HERE), "mod")
MOD_NAME = "Basement Slots (No Patch)"
MOD_ID = "basement_slots_np"

ROOF = 32
FLOOR_TILE = 425
HUB_W, HUB_H = 2300, 1500
LAYERS = ["Floor", "Floor_decoration", "Floor_outside", "Walls_below", "walls_below_outside",
          "Ferrovia", "walls_above_outside", "Walls_above"]
VANILLA_SLOTS = [(272, 848), (272, 960), (272, 1024), (192, 848), (128, 848), (192, 1024), (128, 1024)]
MODULES = list(range(1, 13))  # 1 Medical ... 12 Workshop; 2 = Storage
BED, STORAGE, KITCHEN, GYM, GARDEN = 3, 2, 4, 6, 10


def _i(v):
    """A GML real used as an index: integral, else an error (GML would also complain)."""
    f = float(v)
    assert f == int(f), "non-integral index %r" % v
    return int(f)


def _k(v):
    """GML string() of an integral real: "7", not "7.0"."""
    return str(_i(v))


# Exposed game sprites the mod uses: id -> (width, height, xoffset, yoffset, frames), from VM/data.win SPRT
SPRITES = {
    9001.0: ("s_nw_floor_hatch", 64, 32, 32, 16, 3),
    9002.0: ("s_tombino", 20, 20, 0, 0, 1),
}


class Instance(dict):
    """A GML instance: sprite_width/height/xoffset/yoffset and image_number follow sprite_index."""
    _DERIVED = {"sprite_width": 1, "sprite_height": 2, "sprite_xoffset": 3, "sprite_yoffset": 4, "image_number": 5}

    def __contains__(self, k):
        return k in self._DERIVED or dict.__contains__(self, k)

    def __getitem__(self, k):
        if k in self._DERIVED:
            spr = SPRITES[dict.get(self, "sprite_index")]
            return float(spr[self._DERIVED[k]])
        return dict.__getitem__(self, k)

    def drawn_rect(self):
        spr = SPRITES[self["sprite_index"]]
        x0, y0 = self["x"] - spr[3], self["y"] - spr[4]
        return (x0, y0, x0 + spr[1], y0 + spr[2])


class GameAbort(Exception):
    """show_error(..., true): the game closes."""


class GmlError(Exception):
    """A GML runtime error. In a mod callback, mods_perform_event catches it: 'Code failure' popup."""


class GmlMethod:
    """A GML function value (method). Called from Catspeak as fn(env, *args)."""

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
    """One game process. Globals live as long as the process (like the real game)."""

    def __init__(self, mod_enabled=True, cow_arrays=False, patched_slots=None, no_bridge=False,
                 strict_and_or=False, blocked_cells=(), registry_key=MOD_NAME,
                 registry_enabled=True, registry_wraps=False, lang="english"):
        self.lang = lang
        self.registry_wraps = registry_wraps  # the registry keeps a wrapper, not the mod's own function
        self.registry_key = registry_key  # the key of this mod's entry in global.Mods_Data
        self.registry_enabled = registry_enabled
        self.mod_enabled = mod_enabled
        self.cow_arrays = cow_arrays            # array_set on a global array does not stick
        self.no_bridge = no_bridge
        self.strict_and_or = strict_and_or
        self.blocked_cells = set(blocked_cells)  # (layer, x, y) with a tile in the basement area
        self.logs = []
        self.tile_writes = []    # every TileSet the mod made: (layer, cx, cy, tile)
        self.code_failures = []  # errors mods_perform_event caught (each one is a popup + crash report)
        self.spawn_xy = (591.0, 911.0)  # where the player appears in the hideout (the game saves it)
        self.player_inst = None
        self.aborted = None
        self.frame = 0
        self.saves = {}          # name -> {"db":..., "files":...}
        self.save_name = None
        self.db = None
        self.files = None        # this save's FileData for the mod
        self.room = "r_main_menu"
        self.instances = []
        self.tiles = {}
        self.solids = []
        self.lights = []
        self.interact = {}
        self.events = {}
        self.filters = {}
        self.mod_objects = {}
        self.env = None
        self.G = {}
        self._init_globals(patched_slots)
        if mod_enabled:
            self._boot_mod()

    # -- globals and game scripts --------------------------------------------------------------
    def _init_globals(self, patched_slots):
        G = self.G
        n = patched_slots or 7
        G["sl_id"] = []
        G["sl_free"] = []
        G["sl_base_id"] = []
        G["base_id"] = [0] + MODULES
        G["base_lvl"] = [0] * 13
        G["Mods_Data"] = {}
        G["__Mods_Context_Current"] = None
        if not self.no_bridge:
            G["__katspeak_get_gml_interface"] = GmlMethod(self._factory, "__katspeak_get_gml_interface")
        for name in ("base_load", "base_slots_rebuild", "scr_save_skill_and_base", "base_reset", "lista_base"):
            G[name] = GmlMethod(getattr(self, name), name)
        self._patched = n
        self.lista_base()

    def lista_base(self):
        G = self.G
        n = self._patched
        for a in range(n):  # element writes, like the bytecode: arrays are never recreated
            v = (a, 2 if a == 0 else 0, STORAGE if a == 0 else -1)
            for key, val in zip(("sl_id", "sl_free", "sl_base_id"), v):
                arr = G[key]
                if a < len(arr):
                    arr[a] = val
                else:
                    arr.append(val)
        if self.db is not None:
            self.base_load()

    def base_load(self):
        G, db = self.G, self.db
        if db is None:
            return
        for m in G["base_id"]:
            G["base_lvl"][m] = db["Base"].get(str(m), 0)
        for i in range(len(G["sl_id"])):
            s = _i(G["sl_id"][i])
            k = STORAGE if s == 0 else -1
            kk = 2 if s == 0 else 0
            self._set("sl_base_id", s, db["Base slot"].get(_k(s), k))
            self._set("sl_free", s, db["Base slot occupato"].get(_k(s), kk))
            if s == 0:
                G["sl_free"][s] = 2
                G["sl_base_id"][s] = STORAGE
            elif not (G["sl_free"][s] == 2 and G["sl_base_id"][s] in G["base_id"]):
                G["sl_free"][s] = 0
                G["sl_base_id"][s] = -1

    def _set(self, key, i, v):
        arr = self.G[key]
        i = _i(i)
        while len(arr) <= i:  # GML grows an array written past its end
            arr.append(0)
        arr[i] = v

    def base_reset(self):
        G = self.G
        for i in range(len(G["base_id"])):
            self._set("base_lvl", i, 0)
            self._set("sl_base_id", i, STORAGE if i == 0 else -1)
            self._set("sl_free", i, 2 if i == 0 else 0)
        G["base_lvl"][BED] = 1
        G["sl_base_id"][2] = BED
        G["sl_free"][2] = 2

    def scr_save_skill_and_base(self):
        G, db = self.G, self.db
        for m in G["base_id"]:
            db["Base"][str(m)] = G["base_lvl"][m]
        for i in range(len(G["sl_id"])):
            s = _i(G["sl_id"][i])
            db["Base slot"][_k(s)] = G["sl_base_id"][s]
            db["Base slot occupato"][_k(s)] = G["sl_free"][s]
        self.saves[self.save_name] = {"db": copy.deepcopy(db), "files": copy.deepcopy(self.files)}

    def _check_slot(self, slot):
        slot = _i(slot)
        if slot < 0 or slot >= len(self.G["sl_base_id"]):
            self.aborted = "Slot index invalid (%s)" % slot
            raise GameAbort(self.aborted)

    def base_get_free(self, slot):
        self._check_slot(slot)
        return self.G["sl_free"][_i(slot)] == 0

    def base_find_slot(self, module):
        G = self.G
        for i in range(len(G["sl_base_id"])):
            if G["sl_base_id"][i] == module and G["sl_free"][i] == 2:
                return i
        return -1

    def base_install(self, module, slot):
        """The game's base_install: uniqueness, no bound or occupancy check, rebuild, save."""
        assert self.room == "r_hub"
        if self.base_find_slot(module) != -1:
            return False
        self.G["sl_base_id"][slot] = module
        self.G["sl_free"][slot] = 2
        self.base_slots_rebuild()
        self.scr_save_skill_and_base()
        return True

    def base_build(self, module, slot):
        """Build screen on an empty slot: builds the module (level 1) or puts back a built one, then installs."""
        if self.G["base_lvl"][module] <= 0:
            self.G["base_lvl"][module] = 1
        return self.base_install(module, slot)

    def base_uninstall(self, slot):
        self._check_slot(slot)
        slot = _i(slot)
        self.G["sl_base_id"][slot] = -1
        self.G["sl_free"][slot] = 0
        self.base_slots_rebuild()
        self.scr_save_skill_and_base()

    def base_slots_rebuild(self):
        if self.room != "r_hub":
            return
        for inst in self.instances:
            if inst["object"] == "obj_base_parent":
                self._alarm0(inst)

    def _alarm0(self, inst):
        self._check_slot(inst["slot"])
        slot = _i(inst["slot"])
        inst["module"] = self.G["sl_base_id"][slot]
        inst["stamped"] = self.G["sl_free"][slot] == 2
        # both branches of Alarm_0 end in scr_destroy_base_decor:
        # surface_free(obj_object_shadow.surface_shadow), unguarded
        if not any(i["object"] == "obj_object_shadow" for i in self.instances):
            raise GmlError("scr_destroy_base_decor: no obj_object_shadow instance")

    # -- instances -----------------------------------------------------------------------------
    def instance_create_depth(self, x, y, depth, obj):
        name = self.object_names[int(obj)]
        inst = {"object": name, "x": float(x), "y": float(y), "depth": float(depth), "visible": True}
        self.instances.append(inst)
        if name == "obj_base_parent":
            inst.update(slot=-1, alarm0=1, module=-1, stamped=False)
            if self.room == "r_hub":
                site = {"object": "obj_base_build_site", "x": x + 24, "y": y + 26, "parent": inst,
                        "slot": -1, "refresh": 30}
                self.instances.append(site)
        return inst

    def step(self, n=1):
        for _ in range(n):
            self.frame += 1
            for inst in list(self.instances):
                if inst["object"] == "obj_base_parent" and inst.get("alarm0", 0) > 0:
                    inst["alarm0"] -= 1
                    if inst["alarm0"] == 0:
                        self._alarm0(inst)
                if inst["object"] == "obj_base_build_site":
                    inst["slot"] = inst["parent"]["slot"]
                    inst["refresh"] -= 1
                    if inst["refresh"] <= 0:
                        inst["refresh"] = 30
                        inst["empty"] = self.base_get_free(inst["slot"])

    def slot_instances(self):
        return [i for i in self.instances if i["object"] == "obj_base_parent"]

    # -- rooms, saves --------------------------------------------------------------------------
    def _hub_tiles(self):
        t = {}
        for (x, y) in [(352, 1056)] + [(cx * 16, cy * 16) for cx in range(0, 60) for cy in range(55, 70)]:
            t[("Floor", x // 16, y // 16)] = FLOOR_TILE
        for cx in range(1200 // 16, 2288 // 16):
            for cy in range(0, 320 // 16):
                t[("Walls_above", cx, cy)] = ROOF
        for (layer, x, y) in self.blocked_cells:
            t[(layer, x // 16, y // 16)] = 77
        return t

    def _leave_room(self):
        self.instances = []
        self.tiles = {}
        self.solids = []
        self.lights = []
        self.interact = {}

    def _enter_hub(self):
        self._leave_room()
        self.room = "r_hub"
        self.tiles = self._hub_tiles()
        obj = self.object_index("obj_base_parent")
        for n, (x, y) in enumerate(VANILLA_SLOTS[: self._patched]):
            inst = self.instance_create_depth(x, y, 0, obj)
            inst["slot"] = n  # obj_base_slot_N Create: event_inherited(); slot = N-1
        self.spawn_player()
        # gml_Room_r_hub_Create runs after the room instances' Create events
        self.instances.append({"object": "obj_object_shadow"})
        self.step(3)

    def spawn_player(self):
        """obj_player_room_spawn -> player_create: obj_player_parent Create runs lista_base (and base_load),
        then obj_player Create fires enter_hub. player_create destroys an existing one first."""
        if self.player_inst in self.instances:
            self.instances.remove(self.player_inst)
        self.player_inst = {"object": "obj_player", "x": float(self.spawn_xy[0]), "y": float(self.spawn_xy[1])}
        self.instances.append(self.player_inst)
        self.lista_base()
        self.fire("enter_hub")

    @property
    def player(self):
        return [self.player_inst["x"], self.player_inst["y"]]

    def new_game(self, name):
        self.save_name = name
        self.db = {"Base": {}, "Base slot": {}, "Base slot occupato": {}}
        self.files = {}
        self.base_reset()
        self.scr_save_skill_and_base()
        self._enter_hub()

    def load(self, name):
        self.save_name = name
        s = self.saves[name]
        self.db = copy.deepcopy(s["db"])
        self.files = copy.deepcopy(s["files"])
        self._enter_hub()

    def raid_and_back(self):
        self.scr_save_skill_and_base()
        self._leave_room()
        self.room = "r_raid"
        self.step(5)
        self._enter_hub()

    def to_menu(self):
        self._leave_room()
        self.room = "r_main_menu"

    def reload_mods(self):
        """Mods refresh in place: tiles/solids/lights/rows undone, instances and globals kept."""
        self.fire("mod_unload")
        saved_instances = self.instances
        tiles = self._hub_tiles() if self.room == "r_hub" else {}
        self.solids, self.lights, self.interact = [], [], {}
        self.tiles = tiles
        self.instances = [i for i in saved_instances if i["object"] not in ("bs_hatch", "light")]
        self.G["Mods_Data"] = {"Quality of Life": {"enabled": True, "mod_name": "Quality of Life",
                                                   "event_functions": {"enter_hub": None}}}
        self._boot_mod()

    def switch(self, lang):
        """The player picks another language in the settings."""
        self.lang = lang
        self.fire("language_changed", lang)

    def _entry(self):
        return self.G["Mods_Data"].setdefault(self.registry_key, {
            "enabled": self.registry_enabled, "mod_name": self.registry_key, "mod_id": MOD_ID,
            "event_functions": {}})

    def fire(self, event, *args):
        """mods_perform_event: the mod's own entry is the context during the call, then put back."""
        fn = self.events.get(event)
        if fn is not None:
            prior = self.G["__Mods_Context_Current"]
            self.G["__Mods_Context_Current"] = self._entry()
            try:
                self.env.call(fn, *args)
            except GmlError as exc:  # mods_perform_event's catch: popup, crash report, play goes on
                self.code_failures.append("%s: %s" % (event, exc))
            finally:
                self.G["__Mods_Context_Current"] = prior

    # -- the GML interface -----------------------------------------------------------------------
    object_names = ["obj_base_parent", "obj_base_build_site", "obj_player", "obj_object_shadow"]

    def object_index(self, name):
        return self.object_names.index(name)

    def _factory(self):
        g = self
        G = self.G
        assert G.get("is_vec3", None) is not None and G.get("is_vec4", None) is not None, \
            "factory called without the is_vec3/is_vec4 placeholders"

        def asset_get_index(name):
            if name in g.object_names:
                return g.object_index(name)
            if name in ("base_load", "base_slots_rebuild", "scr_save_skill_and_base"):
                return 100 + ["base_load", "base_slots_rebuild", "scr_save_skill_and_base"].index(name)
            return -1

        def method(_self, idx):
            name = ["base_load", "base_slots_rebuild", "scr_save_skill_and_base"][int(idx) - 100]
            return G[name]

        def array_set(arr, i, v):
            if g.cow_arrays and any(arr is G[k] for k in ("sl_id", "sl_free", "sl_base_id")):
                return  # a copy was written
            i = int(i)
            while len(arr) <= i:
                arr.append(0)
            arr[i] = v

        def vget(inst, key):
            return inst.get(key)

        def vset(inst, key, v):
            inst[key] = v

        api = {
            "variable_global_get": lambda n: G.get(n),
            "variable_global_set": lambda n, v: G.__setitem__(n, v),
            "asset_get_index": asset_get_index,
            "method": method,
            "is_method": lambda v: isinstance(v, GmlMethod),
            "is_array": lambda v: isinstance(v, list),
            "is_real": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "array_length": lambda a: len(a),
            "array_set": array_set,
            "instance_create_depth": lambda x, y, d, o: g.instance_create_depth(x, y, d, o),
            "instance_number": lambda o: len([i for i in g.instances if i["object"] == g.object_names[int(o)]]),
            "instance_find": lambda o, n: [i for i in g.instances if i["object"] == g.object_names[int(o)]][int(n)],
            "instance_exists": lambda i: g.instance_exists(i),
            "variable_instance_get": vget,
            "variable_instance_set": vset,
            "is_struct": lambda v: isinstance(v, dict),
        }
        return catspeak.CatStruct({k: (lambda f: (lambda env, *a: _cat(f(*a))))(f) for k, f in api.items()})

    def instance_exists(self, i):
        if isinstance(i, (int, float)) and not isinstance(i, bool):  # an object index
            name = self.object_names[int(i)]
            return any(x["object"] == name for x in self.instances)
        # a deactivated instance (the hideout culls far lights and solids) reads as not existing
        return any(x is i and not x.get("deactivated") for x in self.instances)

    # -- Mod API builtins ----------------------------------------------------------------------
    def _struct(self, s):
        return self.G if s == -5 else s

    def builtins(self):
        g = self

        def log(env, text):
            # __MODS5_ModLog reads __Mods_Context_Current.mod_id (a missing struct member throws in GML)
            ctx = g.G.get("__Mods_Context_Current")
            if isinstance(ctx, dict) and "mod_id" not in ctx:
                raise RuntimeError("ModLog: the current mod context has no mod_id")
            g.logs.append(str(text))
            return True

        def struct_exists(env, s, k):
            return k in g._struct(s)

        def struct_get(env, s, k):
            # the game's StructGet reads only when is_struct(argument0): -(5) always gives undefined
            return s.get(k) if isinstance(s, dict) else None

        def struct_set(env, s, k, v):
            g._struct(s)[k] = v

        def struct_remove(env, s, k):
            g._struct(s).pop(k, None)

        def struct_names(env, s):
            return list(g._struct(s).keys())

        def script_get(env, name):
            ctx = g.G.get("__Mods_Context_Current")
            scripts = ctx.get("scripts") if isinstance(ctx, dict) else None
            scripts = g._struct(scripts) if scripts is not None else {}
            return scripts.get(name)

        def tile_get(env, layer, x, y):
            if layer not in LAYERS:
                return -1
            if x < 0 or y < 0 or x >= HUB_W or y >= HUB_H:
                return -1
            return g.tiles.get((layer, int(x) // 16, int(y) // 16), 0)

        def tile_set(env, layer, x, y, tile):
            if layer not in LAYERS:
                return False
            g.tiles[(layer, int(x) // 16, int(y) // 16)] = tile
            g.tile_writes.append((layer, int(x) // 16, int(y) // 16, tile))
            return True

        def event_assign(env, ev, fn):
            g.events[ev] = fn
            g._entry()["event_functions"][ev] = (lambda env, *a: env.call(fn, *a)) if g.registry_wraps else fn

        def filter_assign(env, fid, fn):
            g.filters[fid] = fn

        def file_read(env, key, default=None):
            return g.files.get(key, default) if g.files is not None else default

        def file_write(env, key, value):
            g.files[key] = value

        def interact_add(env, iid, x, y, r, label, fn):
            g.interact[iid] = (x, y, r, label, fn)
            return True

        def obj_spawn(env, oid, x, y):
            inst = Instance(object=oid, x=float(x), y=float(y), image_speed=1.0, image_index=0.0)
            g.instances.append(inst)
            for fn in g.mod_objects.get(oid, {}).get("create_event", []):
                env.call(fn, inst)
            return inst

        def obj_add_script(env, oid, ev, fn):
            g.mod_objects.setdefault(oid, {}).setdefault(ev, []).append(fn)

        def push(env, arr, *vals):
            arr.extend(vals)

        def player_set(env, x, y):
            g.player_inst["x"], g.player_inst["y"] = float(x), float(y)
            return True

        def light_add(env, x, y, t="general"):
            inst = {"object": "light", "x": x, "y": y, "type": t}
            g.instances.append(inst)
            g.lights.append(inst)
            return inst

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
            "ArrayLength": lambda env, a: len(a),
            "ArrayPush": push,
            "String": lambda env, v: ("%g" % v) if isinstance(v, float) else str(v),
            "GameIsInHub": lambda env: g.room == "r_hub",
            "LanguageGetCurrent": lambda env: g.lang,
            "RoomGetCurrent": lambda env: g.room,
            "TileGet": tile_get,
            "TileSet": tile_set,
            "SolidAdd": lambda env, *a: g.solids.append(a) or True,
            "LightAdd": light_add,
            "GetInstanceOfObject": lambda env, name: next(
                (i for i in g.instances if i["object"] == name), -1.0),
            "InstanceExists": lambda env, i: isinstance(i, dict) and g.instance_exists(i),
            "InteractableAdd": interact_add,
            "PlayerSetPosition": player_set,
            "ObjectExists": lambda env, oid: oid in g.mod_objects,
            "ObjectCreate": lambda env, oid: g.mod_objects.setdefault(oid, {}),
            "ObjectSetType": lambda env, oid, t: None,
            "ObjectAddScript": obj_add_script,
            "ObjectSpawn": obj_spawn,
            "SpriteGetWidth": lambda env, s: 32,
            "SpriteGetHeight": lambda env, s: 32,
            "s_nw_floor_hatch": 9001.0,
            "s_tombino": 9002.0,
            "EventAssignFunction": event_assign,
            "FilterAssignFunction": filter_assign,
            "FileDataRead": file_read,
            "FileDataWrite": file_write,
        }

    def _boot_mod(self):
        self.events = {}
        self.filters = {}
        self.env = catspeak.ModEnv(self.builtins())
        if self.strict_and_or:
            self.env.__class__ = NoShortCircuitEnv
        prior = self.G["__Mods_Context_Current"]
        self.G["__Mods_Context_Current"] = self._entry()
        try:
            self.env.run_file(os.path.join(MOD_DIR, "init.script"))
        finally:
            self.G["__Mods_Context_Current"] = prior

    def filter(self, fid, value, *args):
        fn = self.filters.get(fid)
        if fn is None:
            return value
        r = self.env.call(fn, value, *args)
        return value if r is None else r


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
