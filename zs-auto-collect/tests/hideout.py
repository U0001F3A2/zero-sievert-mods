"""A model of the hideout for Hideout Auto Collect, written from the 1.5.2 bytecode: base_output_taken / take,
base_module_daily_chest, obj_chest_general (Create, Alarm_0), time_restock_traders, db_* and FileData. The mod's real
script runs against it. It proves the mod's logic against this reading of the game, not the reading itself."""
import copy
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import catspeak  # noqa: E402

SCRIPT = Path(os.environ.get("MOD_FILE", ROOT / "mod" / "init.script"))
FORGE, SCAV, GARDEN, AMMO, GYM = 8, 9, 10, 11, 6
CHEST = {FORGE: 901, SCAV: 902, GARDEN: 903, AMMO: 904}
PARENT, PLAYER, LIGHT = 50, 51, 52
LIMIT = {"scrap": 50, "food": 20, "shell": 60, "box": 1, "pack": 1, "gun": 1, "vest": 1, "tape": 1}
KIND = {"box": "container", "pack": "container", "gun": "weapon", "vest": "armor"}
HOLDS = {"box": "scrap", "pack": "shell"}
SIZE = {"gun": (4, 2), "vest": (2, 3), "box": (2, 2)}


class Loot(dict):
    """class_loot: JsonStringify refuses it, SnapDeepCopy makes it plain."""


class Inst(dict):
    __hash__ = object.__hash__

    def __eq__(self, other): return self is other


class Method:
    def __init__(self, f): self.f = f
    def __call__(self, env, *a): return self.f(*a)


def snap(v):
    if isinstance(v, dict): return {k: snap(x) for k, x in v.items()}
    return [snap(x) for x in v] if isinstance(v, list) else v


def row(item, n, cell=0, **k):
    return Loot(dict(item=item, quantity=n, x=cell % 8 * 16 + .5, y=cell // 8 * 16 + .5, rotation=0, durability=100,
                     placement="other inventory", seen=True, created_from_player=False), **k)


def cells(r):
    w, h = SIZE.get(r["item"], (1, 1))
    if r["rotation"] == 90: w, h = h, w
    x, y = int((r["x"] + 1) // 16), int((r["y"] + 1) // 16)
    return {(x + a, y + b) for a in range(w) for b in range(h)}


def check_tab(rows):
    seen = set()
    for r in rows:
        if r["quantity"] <= 0: continue
        c = cells(r)
        assert not c & seen and all(0 <= x < 8 and 0 <= y < 11 for x, y in c), ("overlap or outside", r)
        seen |= c


class Hideout:
    def __init__(self, tabs=None, modules=None, out=None, lang="english", bridge=True, missing=(), coop=None):
        """tabs: list of row lists, None = never written. modules: {id: level}. out: {id: rows made each day}."""
        self.modules = modules or {FORGE: 1}
        self.out = out or {FORGE: [("scrap", 10)]}
        self.ntabs = len(tabs or [None])
        self.save = {"chest": {}, "general": {"taken": {}, "mods": {}}}
        for i, t in enumerate(tabs or []):
            if t is not None: self.save["chest"][f"chest_{i}"] = {"items": t}
        self.loot, self.opened, self.lang, self.coop = {}, None, lang, coop
        self.hub, self.inv, self.insts, self.frames = False, False, [], 0
        self.notices, self.logs, self.saves, self.made, self.events = [], [], 0, [], {}
        self.alarm_works, self.after_event = True, None
        self.clock, self.settings, self.ready, self.buttons, self.messages, self.off = 1000 + 12 / 24, {}, True, {}, [], set()
        self.G = {"Mods_Data": {"x": {"enabled": True, "event_functions": self.events}}, "__Mods_Context_Current": None}
        if bridge:
            self.G["__katspeak_get_gml_interface"] = lambda env: self.interface()
            for n in ("db_read_ext", "db_open", "db_write", "db_close", "db_section_delete", "db_force_save_soft",
                      "item_container_get_item_id", "base_output_taken", "base_output_take", "base_module_daily_chest", "time_local_clock", "coop_local_settings_ready"):
                if n not in missing: self.G[n] = Method(getattr(self, n))
        self.env = catspeak.ModEnv(self.api())
        self.env.run_file(SCRIPT)

    # -- the GML interface
    def interface(self):
        assert "is_vec3" in self.G and "is_vec4" in self.G
        f = {"variable_global_get": self.G.get, "asset_get_index": lambda n: {"obj_base_parent": PARENT, "obj_player": PLAYER, "obj_light_controller": LIGHT}.get(n, -1),
             "method": lambda s, i: None, "is_method": lambda v: isinstance(v, Method),
             "instance_number": lambda o: float(len(self.of(o))), "instance_find": lambda o, n: (self.of(o) + [None] * 9)[int(n)],
             "instance_exists": lambda i: any(i is x for x in self.insts), "instance_create_depth": self.create,
             "instance_destroy": self.destroy, "variable_instance_get": lambda i, k: i.get(k),
             "variable_instance_set": lambda i, k, v: i.__setitem__(k, v)}
        return {k: (lambda g: lambda env, *a: g(*a))(g) for k, g in f.items()}

    def of(self, o): return [i for i in self.insts if i["object"] == o]

    def create(self, x, y, depth, obj):
        assert self.hub
        i = Inst(object=obj, x=x, y=y, visible=True, alarm=2, already_looted=False, n=100000 + len(self.made))
        self.insts.append(i); self.made.append(i); return i

    def destroy(self, i): self.insts = [x for x in self.insts if x is not i]

    # -- the save
    def db_open(self, a): assert self.opened is None, "db_open twice"; self.opened = a
    def db_close(self): self.opened = None
    def section(self, db): return self.loot if db == "all loot" else self.settings if db == "local settings" else self.save[db]
    def time_local_clock(self, t): return t
    def coop_local_settings_ready(self): return self.ready
    def db_read_ext(self, db, sec, key, default): return self.section(db).get(sec, {}).get(key, default)
    def db_write(self, sec, key, v): self.section(self.opened).setdefault(sec, {})[key] = v
    def db_section_delete(self, sec): self.section(self.opened).pop(sec, None)
    def db_force_save_soft(self, db): assert db in ("chest", "local settings"); self.saves += 1

    def file_write(self, env, k, v):
        data = snap(self.save["general"]["mods"].get("m", {})); data[k] = v; self.save["general"]["mods"]["m"] = data

    def file_read(self, env, k, d=None): return self.save["general"]["mods"].get("m", {}).get(k, d)

    # -- the modules
    def item_container_get_item_id(self, i): return HOLDS[i]
    def base_output_taken(self, i, slot=-1): return self.save["general"]["taken"].get(str(int(i)), False)
    def base_output_take(self, i): self.save["general"]["taken"][str(int(i))] = True
    def base_module_daily_chest(self, i): return CHEST.get(int(i))

    def generate(self, c):
        """obj_chest_general Alarm_0: the items, the event, then the write, unless the crate is gone."""
        mid = next(k for k, v in CHEST.items() if v == c["object"])
        rows = [row(a, n, i % 88, **(b[0] if b else {})) for i, (a, n, *b) in enumerate(self.out.get(mid, []))]
        self.fire("loot_generated", c, "base", rows)
        if self.after_event: self.after_event(rows)      # another mod's handler, later in the order
        if any(c is x for x in self.insts): self.loot["chest_" + self.string(None, c)] = {"items": rows}

    def press_f(self, mid):
        if not self.base_output_taken(mid):
            c = self.create(0, 0, 0, CHEST[mid]); self.base_output_take(mid); return c

    def day(self, n=1):
        """n mornings pass. However many, the flags are only cleared."""
        self.clock += n
        for i in self.of(LIGHT): i["game_time_played"] = self.clock
        self.save["general"]["taken"].clear()

    def title(self): self.leave(); self.fire("draw_gui"); return self
    def click(self): self.title(); self.buttons["missed_days"][1]("missed_days"); return self

    # -- running
    def fire(self, n, *a):
        if n in self.events:
            self.G["__Mods_Context_Current"] = None; self.events[n](*a)

    def enter(self):
        self.loot.clear(); self.hub, self.inv = True, False
        self.insts = [Inst(object=PARENT, id_base=float(m), slot=float(n), lvl_now=float(l)) for n, (m, l) in enumerate(self.modules.items())]
        self.insts += [Inst(object=PARENT, id_base=-1., slot=6., lvl_now=0.), Inst(object=PLAYER, x=500., y=400.), Inst(object=LIGHT, game_time_played=self.clock)]
        self.fire("enter_hub"); return self

    def leave(self): self.hub, self.insts = False, []

    def reload(self):
        """Quit to the menu and load: plain structs from the file, and the script from the start."""
        self.leave(); self.save = json.loads(json.dumps(snap(self.save)))
        self.quarantine(); self.events.clear(); self.env = catspeak.ModEnv(self.api()); self.env.run_file(SCRIPT); return self.enter()

    def quarantine(self):
        """hotfix_quarantine_unknown_items: on a load, bare items of a missing mod leave every list in the save. What came
        from the stash returns with the mod; anything else never does."""
        def walk(v):
            for x in v.values() if isinstance(v, dict) else v:
                if isinstance(x, list): x[:] = [e for e in x if not (isinstance(e, dict) and isinstance(e.get("item"), str) and "quantity" in e and e["item"] in self.off)]
                if isinstance(x, (dict, list)): walk(x)
        walk(self.save["general"])

    def frame(self, n=1):
        for _ in range(n):
            self.frames += 1
            for c in list(self.insts):
                if c.get("alarm") and self.alarm_works:
                    c["alarm"] -= 1
                    if not c["alarm"]: self.generate(c)
            before = self.total(crates=False)
            self.fire("draw_gui"); assert self.opened is None
            self.steps = max(getattr(self, "steps", 0), self.env.steps)
            self.watch(before)
        return self

    def watch(self, before): pass

    def run(self): return self.frame(400)

    # -- looking
    def tab(self, n=0): return [r for r in self.save["chest"].get(f"chest_{n}", {}).get("items", []) if r["quantity"] > 0]
    def tabs(self): return [self.tab(i) for i in range(self.ntabs)]
    def store(self): return {k: [r["loot"] for r in v if r["loot"]["quantity"] > 0] for k, v in (self.file_read(None, "store") or {}).items()}
    def all_rows(self): return sum(self.tabs(), []) + sum(self.store().values(), [])

    def total(self, item=None, crates=True):
        t = {}
        for r in self.all_rows() + (sum((v["items"] for v in self.loot.values()), []) if crates else []):
            t[r["item"]] = t.get(r["item"], 0) + r["quantity"]
            if r.get("container_amount"): t[HOLDS[r["item"]]] = t.get(HOLDS[r["item"]], 0) + r["container_amount"]
        return t.get(item, 0) if item else t

    def check(self):
        for t in self.tabs(): check_tab(t)
        for v in self.store().values(): assert len(v) <= 88
        return self

    @staticmethod
    def string(env, v):
        if isinstance(v, Inst): return f"ref instance {v['n']}"
        if isinstance(v, float) and v == int(v): return str(int(v))
        return str(v)

    def api(self):
        def text(env, v, pretty=False):
            def bad(x): return (isinstance(x, dict) and (type(x) is not dict or any(map(bad, x.values())))) or (isinstance(x, list) and any(map(bad, x)))
            return "" if bad(v) else json.dumps(v)
        def sget(env, s, k): return (self.G if s == -5 else s).get(k) if s == -5 or isinstance(s, dict) else None
        def need(f):
            def g(env, i): assert i in LIMIT, ("unknown item asked about", i); return f(i)
            return g
        return {"ModApiGetVersion": lambda e: 5., "ShowMessage": lambda e, t: self.messages.append(t), "ModLog": lambda e, t: self.logs.append(t),
                "LanguageGetCurrent": lambda e: self.lang, "IsStruct": lambda e, v: isinstance(v, dict), "IsArray": lambda e, v: isinstance(v, list),
                "IsString": lambda e, v: isinstance(v, str), "IsNumber": lambda e, v: isinstance(v, (int, float)) and not isinstance(v, bool),
                "StructExists": lambda e, s, k: k in (self.G if s == -5 else s), "StructGet": sget,
                "StructSet": lambda e, s, k, v: (self.G if s == -5 else s).__setitem__(k, v), "StructRemove": lambda e, s, k: (self.G if s == -5 else s).pop(k, None) and None,
                "StructGetNames": lambda e, s: list(s), "ScriptGet": lambda e, k: self.G.get(k), "ArrayLength": lambda e, a: float(len(a)),
                "ArrayPush": lambda e, a, *v: a.extend(v), "ArrayDelete": lambda e, a, i, n: a.__delitem__(slice(int(i), int(i) + int(n))),
                "Min": lambda e, *a: min(a), "Floor": lambda e, v: float(v // 1), "String": self.string, "JsonStringify": text,
                "FileDataRead": self.file_read, "FileDataWrite": self.file_write, "FileDataDelete": lambda e, k: self.save["general"]["mods"].get("m", {}).pop(k, None) is not None, "ItemExists": lambda e, i: i in LIMIT and i not in self.off, "Max": lambda e, *a: max(a),
                "MainMenuButtonAdd": lambda e, i, t, f: self.buttons.__setitem__(i, (t, f)),
                "ItemGetCategory": need(lambda i: KIND.get(i, "misc")), "ItemGetStackLimit": need(lambda i: float(LIMIT[i])),
                "ItemGetSize": need(lambda i: [float(v) for v in SIZE.get(i, (1, 1))]), "StashPageCount": lambda e: float(self.ntabs),
                "GameIsInHub": lambda e: self.hub, "PlayerExists": lambda e: self.hub, "InventoryIsOpen": lambda e: self.inv,
                "CoopIsActive": lambda e: self.coop is not None, "CoopIsAuthority": lambda e: self.coop == "host",
                "CoopNotice": lambda e, t, s=3: self.notices.append(t), "EventAssignFunction": lambda e, n, f: self.events.__setitem__(n, f)}
