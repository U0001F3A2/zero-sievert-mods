"""A model of the ZERO Sievert 1.5.2 code the mod steers, written from the VM/data.win disassembly:
faction_add_rep, faction_set_rep, faction_join, faction_load/save, ux_dlg_root_rows' join guard,
ux_dlg_join_why, player_faction_uniform_active, end_game_all_friends_taken / save_choice,
obj_map_generator Alarm_2 (states 1, 13, 14), obj_quest_mall_ga_base Create.
It proves the mod's logic against this reading of the game, not the reading itself.
"""
import copy, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import catspeak  # noqa: E402

GA, CC, P = "Green Army", "Crimson Corporation", "Player"
MOD = os.environ.get("MOD_FILE", os.path.join(ROOT, "mod", "init.script"))
NAME = "Both Factions (No Patch)"
OBJ = ["obj_leader_faction1", "obj_leader_faction2", "obj_leader_crimson_base", "obj_map_generator", "obj_quest_end_game"]


class Fn:
    def __init__(self, f): self.f = f
    def __call__(self, env, *a): return self.f(*a)


class Eager(catspeak.ModEnv):
    """`and` / `or` evaluate both sides."""


_orig = catspeak.ModEnv._ev_Logical


def _ev(self, node, frame):
    if type(self) is Eager and node.op in ("and", "or"):
        l = self._truth(self._eval(node.left, frame), frame, node, "l")
        r = self._truth(self._eval(node.right, frame), frame, node, "r")
        return (l and r) if node.op == "and" else (l or r)
    return _orig(self, node, frame)


catspeak.ModEnv._ev_Logical = _ev


def new_save(ga=389.09, cc=391.47, joined=""):
    return {"joined": joined, "rep": {GA: ga, CC: cc}, "progress": {}, "active": [], "choice": -1,
            "all_friends": False, "files": {}, "npc": [], "skins": []}


class Net:
    """A co-op session: slot 0 hosts. Shared and player state reach everyone at once."""
    def __init__(self): self.games, self.state, self.pstate, self.desc = [], {}, {}, None
    def add(self, g): g.net, g.slot = self, len(self.games); self.games.append(g)
    def drop(self, g):
        self.games.remove(g); self.pstate.pop(g.slot, None)
        if len(self.games) == 1: self.state.clear(); self.pstate.clear()    # __coop_mod_session_reset
    def descriptor(self):
        """coop_raid_descriptor: the host's quests and progress plus every peer's active quests"""
        prog, act = dict(self.games[0].save["progress"]), []
        for g in self.games:
            act += [q for q in g.save["active"] if q not in act]
        return {"qlp": prog, "qs": [{"id": q} for q in act]}


class Game:
    def __init__(self, save, mod=True, eager=False, coop=False, patched=False):
        self.save, self.mod, self.coop = save, mod, coop
        self.net, self.slot, self.in_hub, self.backup = Net(), 0, False, None
        self.net.games.append(self)
        self.logs, self.events, self.hooks = [], {}, {}
        self.G = {"faction_joined": "", "end_game_all_friends": False, "end_game_choice": -1,
                  "Mods_Data": {}, "__Mods_Context_Current": None}
        self.inst, self.player = [], None
        for n in ("faction_set_rep", "faction_get_rep", "item_armor_get_faction", "train_skin_sync"):
            self.G[n] = Fn(getattr(self, n))
        if patched: self.G["dual_factions_state"] = Fn(lambda: {})
        self.G["__katspeak_get_gml_interface"] = Fn(self._factory)
        if mod:
            self.env = (Eager if eager else catspeak.ModEnv)(self._builtins())
            self._ctx(lambda: self.env.run_file(MOD))

    # -- mod plumbing
    def _entry(self): return self.G["Mods_Data"].setdefault(NAME, {"enabled": True, "mod_id": "x", "event_functions": {}})
    def _ctx(self, f):
        old = self.G["__Mods_Context_Current"]; self.G["__Mods_Context_Current"] = self._entry()
        try: return f()
        finally: self.G["__Mods_Context_Current"] = old
    def fire(self, ev, *a):
        if ev in self.events: self._ctx(lambda: self.env.call(self.events[ev], *a))

    def _factory(self):
        g = self
        assert "is_vec3" in g.G and "is_vec4" in g.G
        def aset(a, i, v): a[int(i)] = v
        api = {"variable_global_get": lambda n: g.G.get(n), "variable_global_set": lambda n, v: g.G.__setitem__(n, v),
               "asset_get_index": lambda n: OBJ.index(n) if n in OBJ else -1, "method": lambda s, i: None,
               "is_method": lambda v: isinstance(v, Fn), "is_array": lambda v: isinstance(v, list),
               "array_length": len, "array_set": aset,
               "instance_number": lambda o: len([i for i in g.inst if i["o"] == OBJ[int(o)]]),
               "instance_find": lambda o, n: [i for i in g.inst if i["o"] == OBJ[int(o)]][int(n)],
               "instance_exists": lambda i: i in g.inst, "variable_instance_get": lambda i, k: i[k]}
        num = lambda v: float(v) if isinstance(v, int) and not isinstance(v, bool) else v
        return catspeak.CatStruct({k: (lambda f: lambda env, *a: num(f(*a)))(f) for k, f in api.items()})

    def _builtins(self):
        g = self
        S = lambda s: g.G if s == -5 else s
        def sget(env, s): 
            c = g.G["__Mods_Context_Current"].get("scripts"); return S(c).get(s) if c is not None else None
        def push(env, a, *v): a.extend(v)
        def ev(env, n, f): g.events[n] = f; g._entry()["event_functions"][n] = f
        return {"ModLog": lambda e, t: g.logs.append(t), "ShowDebugMessage": lambda e, t: None,
                "StructExists": lambda e, s, k: k in S(s), "StructGet": lambda e, s, k: s.get(k) if isinstance(s, dict) else None,
                "StructSet": lambda e, s, k, v: S(s).__setitem__(k, v), "StructRemove": lambda e, s, k: S(s).pop(k, None) and None,
                "StructGetNames": lambda e, s: list(S(s)), "ScriptGet": sget, "IsString": lambda e, v: isinstance(v, str), "IsStruct": lambda e, v: isinstance(v, dict),
                "ArrayLength": lambda e, a: float(len(a)), "ArrayPush": push, "String": lambda e, v: str(v),
                "CoopIsActive": lambda e: g.coop or len(g.net.games) > 1, "GameIsInHub": lambda e: g.in_hub,
                "CoopIsAuthority": lambda e: g.slot == 0, "CoopGetLocalSlot": lambda e: float(g.slot),
                "CoopGetPlayers": lambda e: [float(x.slot) for x in g.net.games],
                "CoopStateGet": lambda e, k, d=None: g.net.state.get(k, d), "CoopStateSet": g._state_set,
                "CoopPlayerStateGet": lambda e, s, k, d=None: g.net.pstate.get(int(s), {}).get(k, d),
                "CoopPlayerStateSet": lambda e, k, v: g.net.pstate.setdefault(g.slot, {}).__setitem__(k, v),
                "QuestIsComplete": lambda e, q: g.complete(q),
                "FileDataRead": lambda e, k, d=None: g.save["files"].get(k, d),
                "FileDataWrite": lambda e, k, v: g.save["files"].__setitem__(k, v),
                "EventAssignFunction": ev, "ObjectAddScript": lambda e, o, n, f: g.hooks.setdefault((o, n), []).append(f)}

    def _state_set(self, env, k, v):
        assert self.slot == 0, "a guest cannot set shared state"
        self.net.state[k] = v

    # -- the game
    def complete(self, q): return self.G["quest_line_progress"].get(q) == 1
    def active(self, q): return any(e["id"] == q for e in self.G["quest_state"])
    def rep(self, f): return self.G["rep"][f]
    def faction_get_rep(self, a, b): return self.G["rep"][b if a == P else a]
    def item_armor_get_faction(self, armor): return {"ga_armor": GA, "cc_armor": CC}.get(armor, "")
    def try_skin(self, cond, s):
        if cond and s not in self.save["skins"]: self.save["skins"].append(s)
    def train_skin_sync(self):
        self.try_skin(self.G["faction_joined"] == GA, "joined_ga"); self.try_skin(self.G["faction_joined"] == CC, "joined_cc")
    def friends_taken(self): return bool(self.G["end_game_all_friends"]) or self.G["end_game_choice"] == 35
    def _set(self, f, v, prev):
        self.G["rep"][f] = v
        if v != prev: self.fire("reputation_changed", f, prev, v)
    def faction_set_rep(self, a, b, v):
        f = b if a == P else a; self._set(f, min(max(v, 0), 1000), self.rep(f))
    def add_rep(self, f, n):
        prev, fj, mx = self.rep(f), self.G["faction_joined"], 599
        if fj == GA: mx = 249 if f == CC else 1000
        if fj == CC: mx = 249 if f == GA else 1000
        if self.friends_taken(): mx = 1000
        if n != 0: mx = max(mx, prev)
        self._set(f, min(max(prev + n, 0), mx), prev)
    def join(self, f):
        G = self.G
        if self.rep(f) >= 450 and G["faction_joined"] == "":
            G["faction_joined"] = f
            q = "find_convoy_ga" if f == GA else "cctv_camera"
            if q not in self.save["npc"]: self.save["npc"].append(q)
            self.add_rep(CC if f == GA else GA, 0)
            return True
        return False
    def uniform(self):
        fj = self.G["faction_joined"]
        return fj != "" and self.item_armor_get_faction(self.player["armor_now"]) == fj
    def talk(self, f):
        """The conversation with f's leader: is there a Join row, and what does the join page object to?"""
        why = []
        if self.G["faction_joined"] in (GA, CC): why.append("already joined")
        if self.rep(f) < 450: why.append("450")
        return self.G["faction_joined"] == "", why
    def faction_save(self): self.save["joined"], self.save["rep"] = self.G["faction_joined"], dict(self.G["rep"])
    def save_choice(self, c):
        self.G["end_game_choice"] = c; self.save["choice"] = c
        if self.G["end_game_all_friends"]: self.save["all_friends"] = True

    def controller_create(self):
        s, G = self.save, self.G
        G["quest_line_progress"] = dict(s["progress"])
        G["quest_state"] = [{"id": q} for q in s["active"]] + [{"id": ""} for _ in range(30 - len(s["active"]))]
        G["rep"], G["faction_joined"] = dict(s["rep"]), s["joined"]
        G["end_game_choice"] = s["choice"]; G["end_game_all_friends"] = s["all_friends"] or s["choice"] == 35
    def frame(self, n=1):
        for _ in range(n):
            if self.player:
                for f in self.hooks.get(("obj_player", "step_begin_event"), []): self._ctx(lambda: self.env.call(f, self.player))
            for i in list(self.inst):
                if i["o"] == "obj_map_generator" and i["alarm"] > 0:
                    i["alarm"] -= 1
                    if i["alarm"] == 0: self.generate(i)
            self.fire("draw_gui")
    def hub(self, early_player=False):
        self.in_hub = True
        self.inst, self.player = [{"o": OBJ[0], "x": 304., "y": 578.}, {"o": OBJ[1], "x": 768., "y": 816.}], {"x": 1000., "y": 1000., "armor_now": ""}
        if early_player: self.fire("player_spawn"); self.fire("enter_hub"); self.controller_create()
        else: self.controller_create(); self.fire("enter_hub"); self.fire("player_spawn")
        self.frame(2)
    def leave(self): self.in_hub = False; self.faction_save(); self.inst, self.player = [], None
    def raid(self):
        self.leave(); self.inst = [{"o": OBJ[3], "state": 0, "alarm": 3, "x": 0., "y": 0.}]
        self.map = {"mall": [], "zakov": None, "assassins": False, "targets": None}
        self.controller_create(); self.frame(80); self.fire("enter_raid"); return self.map
    def generate(self, g):
        m, s = self.map, g["state"]
        if s == 0 and self.net.desc:       # __coop_gen_inputs_begin, from coop_gen_reseed
            self.backup = (self.G["quest_line_progress"], self.G["quest_state"])
            d = copy.deepcopy(self.net.desc); self.G["quest_line_progress"], self.G["quest_state"] = d["qlp"], d["qs"]
        if s == 20 and self.backup:        # coop_gen_inputs_end_tick
            m["gen_after"] = copy.deepcopy((self.G["quest_line_progress"], self.G["quest_state"]))
            self.G["quest_line_progress"], self.G["quest_state"] = self.backup; self.backup = None
        if s == 1:
            m["zakov"] = "site"
            if self.complete("zakov_outpost_cc"): m["zakov"] = "cc"
            if self.complete("zakov_outpost_ga"): m["zakov"] = "ga"
        if s == 13:
            b, a, c = m["mall"], self.active, self.complete
            if a("place_CCTV_mall"): b.append("cctv")
            if a("target_ga_mall_base"): b.append("kill")
            if c("target_ga_mall_base"): b.append("cc_base")
            if a("kill_assassins"): b.append("kill")
            if c("kill_assassins"): b.append("ga_base")
            m["assassins"] = a("kill_assassins")
        if s == 14: m["targets"] = sorted(e["id"] for e in self.G["quest_state"] if e["id"])
        if s == 16:
            self.player = {"x": 3000., "y": 2000., "armor_now": ""}; self.fire("player_spawn")
        if s == 19: self.fire("map_generated", 0, g, True)
        if s < 20: g["state"] += 1; g["alarm"] = 3
    def at(self, leader):
        o = next(i for i in self.inst if i["o"] == leader); self.player["x"], self.player["y"] = o["x"] + 12, o["y"]; self.frame(2)
    def away(self): self.player["x"], self.player["y"] = 1500., 1500.; self.frame(2)
