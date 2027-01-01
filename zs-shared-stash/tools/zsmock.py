"""Offline co-op simulation of ZERO Sievert's Mod API for the Shared Stash mod.

Several simulated machines each run the REAL ``mod/init.script`` in their own strict Catspeak
interpreter (``tools/catspeak.py``).  The mock models what the protocol depends on:

* per-machine bag, personal stash and FileData, with explicit save points: ``crash()`` rolls all
  three back to the last ``save()`` together (FileData lives inside the save; flush timing is
  undocumented, so the mock never makes it more durable than the bag);
* a co-op session: the host's ``CoopHandleCall`` answers ``CoopCallHost`` (inline on the host /
  in solo, through a latency queue for guests), shared state (host-write, JSON, delivered to
  guests later, full state to late joiners, cleared at session end), session start/end events;
* fault injection on calls: drop the request, drop the reply, end the session in between;
* the inventory screen: mouse, ItemDragGet, LootTake (only shown items; bag/quick slots only on
  the trader screen), InventoryAdd (first free place, quantity silently clamped to the stack
  limit), stash_page_draw, item_dropped_on_mod_ui, item_action;
* draw calls are type-checked and counted, not rendered.

Items are numbers of units per item id; ``units()`` counts every unit a machine owns (bag,
stash, its FileData ledger, deposits still waiting in its journal) so tests can check
conservation across the whole squad.
"""

import copy
import json
import os
import random
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import catspeak  # noqa: E402

MOD_DIR = os.environ.get("SS_MOD_DIR") or os.path.join(os.path.dirname(HERE), "mod")
# container -> the item it holds; InventoryAdd cuts container_amount to one stack of it
# (__mods5_it_loot_build @8304-8484 in the 1.5.2 bytecode)
HOLDS = {"container_scrap_material": "bolts"}
MOD_ID = "shared_stash_coop"

# id -> (w, h, stack, quest, durability)
ITEMS = {
    "bandage": (1, 1, 5, False, False),
    "ammo_545": (1, 1, 60, False, False),
    "bolts": (1, 1, 50, False, False),
    "ak74": (4, 2, 1, False, True),
    "armor_vest": (3, 3, 1, False, True),
    "quest_doc": (1, 1, 1, True, False),
    "long_pole": (9, 1, 1, False, False),
    "container_scrap_material": (1, 1, 1, False, False),
}

SPRITES = ["s_ui_button", "s_ui_button_dark", "s_ui_tab"]


class MockError(Exception):
    pass


def jrt(value):
    """JSON round trip, as values crossing the network or FileData are."""
    return json.loads(json.dumps(value))


def item_units(loot):
    q = loot.get("quantity", 1)
    return int(q) if isinstance(q, (int, float)) and q >= 1 else 1


class Session:
    """The co-op fabric: who is in, shared state, messages in flight, simulated time."""

    def __init__(self, seed=1):
        self.machines = []
        self.active = False
        self.host = None
        self.state = {}  # authoritative shared state (the host's)
        self.time = 0.0
        self.queue = []  # [due_time, seq, fn]
        self.qseq = 0
        self.rng = random.Random(seed)
        self.latency = 0.1
        # fault injection
        self.drop_request_next = 0
        self.drop_reply_next = 0
        self.end_session_after_handler_next = 0
        self.drop_request_prob = 0.0
        self.drop_reply_prob = 0.0
        self.calls = 0
        self.rl_hist = {}  # per guest: times of answered calls (rate limit)
        self.rl_dropped = 0
        self.max_state_bytes = 0
        self.lan = False
        # a shared-state change still on its way from a machine that is no longer the host is not
        # applied (the docs don't say; False applies it anyway, to test both)
        self.drop_exhost_state = True
        self.drop_kind = None  # drop the next call whose args.k is this

    # -- plumbing ------------------------------------------------------------------
    def schedule(self, delay, fn):
        self.qseq += 1
        self.queue.append([self.time + delay, self.qseq, fn])

    def add(self, machine):
        machine.session = self
        machine.slot = len(self.machines)
        self.machines.append(machine)
        return machine

    def in_session(self, m):
        return self.active and m.in_session

    # -- session lifecycle ----------------------------------------------------------
    def start(self, host, guests):
        """host starts hosting; guests join (one after another)."""
        self.active = True
        self.host = host
        host.in_session = True
        host.co_slot = 0
        self.state = host.local_state  # solo state carries into the session on the host
        next_slot = 1
        for g in guests:
            g.in_session = True
            g.co_slot = next_slot
            next_slot += 1
        host.fire("coop_session_started", True)
        for g in guests:
            self.join(g)

    def join(self, g):
        g.in_session = True
        # the guest's own state is replaced by the host's full state
        g.local_state = {}
        g.fire("coop_session_started", False)
        snapshot = jrt(self.state)

        def deliver():
            if not self.in_session(g):
                return
            for k, v in snapshot.items():
                old = g.local_state.get(k)
                g.local_state[k] = v
                g.fire("coop_state_changed", k, old, v)

        self.schedule(self.latency, deliver)

    def end(self):
        """The session ends for everyone (the host left)."""
        if not self.active:
            return
        members = [m for m in self.machines if m.in_session]
        self.active = False
        for m in members:
            m.in_session = False
            m.fail_pending_calls()
            m.fire("coop_session_ended", "ended")
        for m in members:
            m.local_state = {}
        self.state = {}
        self.host = None

    def succession(self, asker):
        """The host's slot first, then the others by slot; [] outside a session."""
        if not self.active or not self.in_session(asker):
            return []
        others = sorted(mm.co_slot for mm in self.machines if mm.in_session and mm is not self.host)
        return [float(self.host.co_slot)] + [float(x) for x in others]

    def player_name(self, asker, slot):
        """A player's name: the local player's in solo play, "" for an empty slot."""
        if not self.active or not self.in_session(asker):
            return asker.name if slot == asker.co_slot or slot == 0 else ""
        for mm in self.machines:
            if mm.in_session and mm.co_slot == slot:
                return mm.name
        return ""

    def steam_id(self, slot):
        """The Steam ID of the player in a slot ("" when unknown: no such player, LAN)."""
        if not self.active or self.lan:
            return ""
        for m in self.machines:
            if m.in_session and m.co_slot == slot:
                return "7656119%010d" % (zlib.crc32(m.name.encode()) % 10**10)
        return ""

    def migrate(self, new_host, late=(), delay=1.0):
        """A mod's game mode with host_migration: the session passes to new_host (Mod API 5).
        Machines in `late` get coop_host_changed `delay` seconds later (the docs don't say how it
        is ordered with the new host's shared state)."""
        old = self.host
        self.host = new_host
        self.state = new_host.local_state  # shared state carries on
        for m in self.machines:
            if m.in_session and m is not new_host:
                m.fail_pending_calls()  # calls waiting for the old host get (undefined, false)
        for m in self.machines:
            if not m.in_session:
                continue
            if m in late:
                def notice(m=m):
                    if self.in_session(m) and self.host is new_host:
                        m.fire("coop_host_changed", m is new_host, float(new_host.co_slot))
                self.schedule(delay, notice)
            else:
                m.fire("coop_host_changed", m is new_host, float(new_host.co_slot))
        return old

    def leave(self, g):
        """One guest leaves (its connection drops): coop_session_ended fires on the machine that
        left, and its session data is cleared afterwards (docs, Co-op/Events and Where They Fire)."""
        g.in_session = False
        g.fail_pending_calls()
        g.fire("coop_session_ended", "left")
        g.local_state = {}

    # -- calls -------------------------------------------------------------------------
    def call(self, caller, name, args, cb):
        full = name if ":" in name else MOD_ID + ":" + name
        text = json.dumps(args, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > 8192:  # "a call is at most 8 KB of JSON"
            caller.log("CoopCallHost: over 8 KB")
            return False
        self.calls += 1
        if not self.in_session(caller) or caller is self.host:
            target = caller
            handler = target.handlers.get(full)
            if handler is None:
                caller.env.call(cb, None, False)
                return True
            try:
                result = target.env.call(handler, caller.co_slot, jrt(args))
            except catspeak.CatspeakError as e:
                caller.log("handler error: %s" % e)
                caller.env.call(cb, None, False)
                return True
            caller.env.call(cb, jrt(result) if result is not None else None, True)
            return True
        # a guest: through the network
        token = object()
        caller.pending_calls[token] = cb
        host = self.host
        drop_req = self.drop_request_next > 0 or self.rng.random() < self.drop_request_prob
        if self.drop_request_next > 0:
            self.drop_request_next -= 1
        if self.drop_kind is not None and isinstance(args, dict) and args.get("k") == self.drop_kind:
            drop_req = True
            self.drop_kind = None
        req = jrt(args)

        def timeout():
            cbx = caller.pending_calls.pop(token, None)
            if cbx is not None:
                caller.env.call(cbx, None, False)

        self.schedule(10.0, timeout)
        if drop_req:
            return True

        def at_host():
            if not self.active or host is not self.host or not self.in_session(caller):
                return
            # "The host answers at most 30 calls a second from each guest; calls above that get
            # no answer" (docs, CoopCallHost): read here as a rolling one-second window
            hist = self.rl_hist.setdefault(caller.name, [])
            while hist and hist[0] <= self.time - 1.0:
                hist.pop(0)
            if len(hist) >= 30:
                self.rl_dropped += 1
                return
            hist.append(self.time)
            handler = host.handlers.get(full)
            if handler is None:
                return
            try:
                result = host.env.call(handler, caller.co_slot, req)
            except catspeak.CatspeakError as e:
                host.log("handler error: %s" % e)
                return
            if self.end_session_after_handler_next > 0:
                self.end_session_after_handler_next -= 1
                self.end()
                return
            drop_rep = self.drop_reply_next > 0 or self.rng.random() < self.drop_reply_prob
            if self.drop_reply_next > 0:
                self.drop_reply_next -= 1
            if drop_rep:
                return
            reply = jrt(result) if result is not None else None

            def at_caller():
                cbx = caller.pending_calls.pop(token, None)
                if cbx is not None:
                    caller.env.call(cbx, reply, True)

            self.schedule(self.latency, at_caller)

        self.schedule(self.latency, at_host)
        return True

    # -- shared state ------------------------------------------------------------------
    def state_set(self, m, key, value):
        full = MOD_ID + ":" + key
        if self.in_session(m) and m is not self.host:
            raise MockError("CoopStateSet on a guest")
        if value is not None:
            # each mod gets 64 KB of shared state (as JSON): over it, nothing is stored
            trial = dict(m.local_state)
            trial[full] = value
            size = sum(len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) for k, v in trial.items() if k.startswith(MOD_ID + ":"))
            self.max_state_bytes = max(self.max_state_bytes, size)
            if size > 64 * 1024:
                return False
        if value is None:
            old = m.local_state.pop(full, None)
        else:
            old = m.local_state.get(full)
            m.local_state[full] = jrt(value)
        new = m.local_state.get(full)
        m.fire("coop_state_changed", full, old, new)
        if self.in_session(m):
            snap = jrt(new) if new is not None else None
            for g in self.machines:
                if g is m or not self.in_session(g):
                    continue

                def deliver(g=g, snap=snap, sender=m):
                    if not self.in_session(g):
                        return
                    # shared state is the host's: a change still on its way from a machine that is
                    # no longer the host (host migration) is not applied (modelling choice: the
                    # docs don't say)
                    if self.drop_exhost_state and (sender is not self.host or g is self.host):
                        return
                    old2 = g.local_state.get(full)
                    if snap is None:
                        g.local_state.pop(full, None)
                    else:
                        g.local_state[full] = snap
                    g.fire("coop_state_changed", full, old2, snap)

                self.schedule(self.latency, deliver)
        return True

    # -- time ----------------------------------------------------------------------------
    def run(self, seconds, step=1.0 / 60.0, draw=True):
        end = self.time + seconds
        while self.time < end - 1e-9:
            self.time += step
            due = sorted([q for q in self.queue if q[0] <= self.time + 1e-9], key=lambda q: (q[0], q[1]))
            for q in due:
                if q in self.queue:
                    self.queue.remove(q)
                    q[2]()
            for m in self.machines:
                m.step(step, draw)

    def settle(self, max_seconds=120):
        """Run until no call is out and every journal is empty (or time runs out)."""
        t0 = self.time
        while self.time - t0 < max_seconds:
            self.run(0.5)
            busy = any(m.pending_calls for m in self.machines)
            if not busy and all(len(m.journal()) == 0 for m in self.machines):
                self.run(1.0)
                return True
        return False


class Machine:
    def __init__(self, name, session, bag_cells=88, strict_and_or=False, lang="english"):
        self.name = name
        self.lang = lang  # LanguageGetCurrent; set_lang() changes it
        self.item_names = {}  # ItemSetName
        self.item_descs = {}  # ItemSetDescription
        self.widths = []  # (text, font) of every StringWidth
        self.session = None
        session.add(self)
        self.co_slot = 0
        self.in_session = False
        self.files = {}
        self.bag = []
        self.stash = [[] for _ in range(3)]
        self.bag_cells = bag_cells
        self.saved = None
        self.local_state = {}
        self.events = {}
        self.filters = {}
        self.handlers = {}
        self.timers = {}
        self.timer_seq = 0
        self.pending_calls = {}
        self.logs = []
        self.notices = []
        self.in_hub = True
        self.player = True
        self.inv_open = False
        self.stash_open = False
        self.trader_open = False
        self.mouse = [0.0, 0.0, False]
        self.drag = None
        self.tracked = {}
        self.count_lag = 0.0  # seconds InventoryAndStashItemCount lags behind the bag
        self.count_hist = {}
        self.stack_override = {}
        self.unknown_items = set()
        self.acquired_hooks = []
        self.font = None  # None = the game's font (current language)
        self.texts = []  # (text, font) of every DrawText
        self.rmouse = False  # right mouse button held
        self.over_mod_ui = 0
        self.input_locked = False
        self.stash_page = 0  # the stash page the screen shows
        self.page_draw = True  # False: the game reports no stash page (stash_page_draw not fired)
        self.page_draw_late = False  # True: stash_page_draw comes after draw_gui in a frame (undocumented order)
        self.hover_items = True  # the game reports the pointer over an item on the shown stash page
        self.created_items = set()  # ItemCreate
        self.globals = {}  # the game's global scope (-5)
        self.draw_calls = 0
        self.ui_caches = {}
        self.actions = set()
        self.strict_and_or = strict_and_or
        self.boot()
        self.save()

    # -- life cycle ----------------------------------------------------------------------
    def boot(self):
        self.events = {}
        self.filters = {}
        self.handlers = {}
        self.timers = {}
        self.pending_calls = {}
        self.actions = set()
        self.env = catspeak.ModEnv(self.builtins())
        if self.strict_and_or:
            self.env.__class__ = _NoShortCircuitEnv
        self.env.run_file(os.path.join(MOD_DIR, "init.script"))

    def save(self):
        self.saved = copy.deepcopy((self.files, self.bag, self.stash))

    def crash(self):
        """The game dies: bag, stash and FileData go back to the last save, the mod reloads."""
        if self.session.host is self and self.session.active:
            self.session.end()
        elif self.in_session:
            self.session.leave(self)
        self.files, self.bag, self.stash = copy.deepcopy(self.saved)
        self.inv_open = self.stash_open = self.trader_open = False
        self.drag = None
        self.boot()
        if self.in_hub:
            self.fire("enter_hub")

    def fail_pending_calls(self):
        pend = list(self.pending_calls.values())
        self.pending_calls = {}
        for cb in pend:
            self.env.call(cb, None, False)

    def fire(self, event, *args):
        fn = self.events.get(event)
        if fn is not None:
            self.env.call(fn, *args)

    def set_lang(self, lang):
        """The player picks another language in the settings."""
        self.lang = lang
        self.fire("language_changed", lang)

    def log(self, text):
        self.logs.append(text)

    def tooltip_lines(self, loot):
        """The lines the mod adds under an item's tooltip (item_tooltip_lines filter)."""
        fn = self.filters.get("item_tooltip_lines")
        if fn is None:
            return []
        return [str(x) for x in self.env.call(fn, [], _to_cat(loot))]

    def note_counts(self):
        if self.count_lag <= 0:
            return
        items = set(self.count_hist) | {l["item"] for l in self.bag} | \
            {l["item"] for p in self.stash for l in p} | set(self.tracked)
        for i in items:
            n = sum(item_units(l) for l in self.bag if l["item"] == i)
            n += sum(item_units(l) for p in self.stash for l in p if l["item"] == i)
            h = self.count_hist.setdefault(i, [])
            if not h:
                h.append((-1e9, n))
            elif h[-1][1] != n:
                h.append((self.session.time, n))

    def step(self, dt, draw=True):
        self.note_counts()
        if self.player:
            for h, t in list(self.timers.items()):
                if h not in self.timers:
                    continue
                t["left"] -= dt
                if t["left"] <= 1e-9:
                    if t["repeat"]:
                        t["left"] += t["sec"]
                    else:
                        del self.timers[h]
                    self.env.call(t["fn"], float(h))
        if draw:
            self.frame()

    def stash_item_under_pointer(self):
        """The item on the shown stash page under the pointer (the game's own hit test), or None."""
        if not (self.inv_open and self.stash_open) or not (0 <= self.stash_page < len(self.stash)):
            return None
        mx, my = self.mouse[0], self.mouse[1]
        if not (1208 <= mx < 1720 and 224 <= my < 928):
            return None
        for l in self.stash[self.stash_page]:
            w, h = ITEMS.get(l.get("item"), (1, 1))[:2]
            if int(l.get("rotation", 0)) != 0:
                w, h = h, w
            x1 = 1208 + 64 * int(l.get("x", 0))
            y1 = 224 + 64 * int(l.get("y", 0))
            if x1 <= mx < x1 + 64 * w and y1 <= my < y1 + 64 * h:
                return l
        return None

    def frame(self):
        self.over_mod_ui = 0
        if self.hover_items:
            l = self.stash_item_under_pointer()
            if l is not None:
                self.fire("inventory_item_hover", l, "stash")
        drawn = self.inv_open and self.stash_open and self.page_draw
        if drawn and not self.page_draw_late:
            self.fire("stash_page_draw", float(self.stash_page), 1208.0, 224.0, 1720.0, 928.0)
        self.fire("draw_gui")
        if drawn and self.page_draw_late:
            self.fire("stash_page_draw", float(self.stash_page), 1208.0, 224.0, 1720.0, 928.0)

    def to_menu(self):
        """Quit to the main menu: leaves any session; no save is loaded."""
        if self.session.host is self and self.session.active:
            self.session.end()
        elif self.in_session:
            self.session.leave(self)
        self.close_inventory()
        self.in_hub = False
        self.player = False

    def load_save(self, saved=None):
        """Load a save from the menu: its bag, stash and FileData; enter the hub."""
        if saved is not None:
            self.files, self.bag, self.stash = copy.deepcopy(saved)
        self.in_hub = True
        self.player = True
        self.fire("enter_hub")

    # -- screen helpers for tests ----------------------------------------------------------
    def open_stash(self):
        self.inv_open = True
        self.stash_open = True
        self.trader_open = False

    def open_trader(self):
        self.inv_open = True
        self.stash_open = False
        self.trader_open = True

    def close_inventory(self):
        self.inv_open = self.stash_open = self.trader_open = False

    def click(self, x, y, hold_frames=3):
        self.mouse = [float(x), float(y), False]
        self.frame()
        self.mouse[2] = True
        for _ in range(hold_frames):
            self.frame()
        self.mouse[2] = False
        self.frame()

    def drag_mod(self, x1, y1, x2, y2):
        """Press on (x1,y1), move to (x2,y2), release (the mod's own drag)."""
        self.mouse = [float(x1), float(y1), False]
        self.frame()
        self.mouse[2] = True
        self.frame()
        self.mouse = [float(x2), float(y2), True]
        self.frame()
        self.frame()
        self.mouse[2] = False
        self.frame()

    def drop_on(self, loot, x, y, origin="player inventory", src=(400, 600)):
        """The game's own drag of `loot`: picked up at `src` (the bag), released at (x, y)."""
        self.mouse = [float(src[0]), float(src[1]), False]
        self.frame()
        self.mouse[2] = True
        self.frame()
        self.drag = {"loot": loot, "from": origin}
        self.frame()
        self.mouse = [float(x), float(y), True]
        self.frame()
        self.frame()
        self.mouse[2] = False
        self.frame()  # draw_gui sees the release while the drag still shows
        if self.over_mod_ui_recent:
            self.drag = None
            self.fire("item_dropped_on_mod_ui", loot, origin, float(x), float(y))
        self.drag = None
        self.frame()

    # -- inventory model -------------------------------------------------------------------
    def stack_limit(self, item):
        if item in self.stack_override:
            return self.stack_override[item]
        if item in self.created_items:
            return 1
        return ITEMS[item][2]

    def used_cells(self):
        return sum(ITEMS[l["item"]][0] * ITEMS[l["item"]][1] for l in self.bag if l["item"] in ITEMS)

    def give(self, item, qty=1, durability=100.0, **extra):
        loot = {"item": item, "quantity": float(qty), "durability": float(durability), "x": 0.0, "y": 0.0, "rotation": 0.0}
        loot.update(extra)
        self.bag.append(loot)
        return loot

    def units(self, item=None):
        """Every unit this machine owns: bag + stash + its ledger + deposits waiting in its journal."""
        out = {}

        def add(it, q):
            if item is None or it == item:
                out[it] = out.get(it, 0) + q

        for l in self.bag:
            add(l["item"], item_units(l))
        for page in self.stash:
            for l in page:
                add(l["item"], item_units(l))
        led = self.files.get("ledger")
        if isinstance(led, dict):
            for page in led.get("pages", []):
                for e in page:
                    add(e["loot"]["item"], item_units(e["loot"]))
        for r in self.journal():
            if r.get("k") == "put":
                l = r["a"]["loot"]
                add(l["item"], item_units(l))
        return out if item is None else out.get(item, 0)

    def journal(self):
        j = self.files.get("journal")
        return j if isinstance(j, list) else []

    def ledger_entries(self):
        led = self.files.get("ledger")
        if not isinstance(led, dict):
            return []
        return [e for page in led.get("pages", []) for e in page]

    def view(self, page=0):
        v = self.local_state.get(MOD_ID + ":p%d" % page)
        return v if isinstance(v, list) else []

    def g(self, name):
        return self.env.globals.get(name)

    # -- builtins ------------------------------------------------------------------------
    def builtins(self):
        m = self
        S = self.session

        def num(*vals):
            for v in vals:
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    raise MockError("expected a number, got %r" % (v,))

        def colour(c):
            if not (isinstance(c, str) and c.startswith("#") and len(c) == 7) and not isinstance(c, (int, float)):
                raise MockError("bad colour %r" % (c,))

        def b_StructGet(env, s, k):
            s = m.globals if s == -5 else s
            if not isinstance(s, dict):
                raise MockError("StructGet on %r" % (s,))
            return s.get(k)

        def b_StructSet(env, s, k, v):
            if not isinstance(s, dict):
                raise MockError("StructSet on %r" % (s,))
            s[k] = v

        def b_StructExists(env, s, k):
            s = m.globals if s == -5 else s
            if not isinstance(s, dict):
                raise MockError("StructExists on %r" % (s,))
            return k in s

        def b_StructGetNames(env, s):
            if not isinstance(s, dict):
                raise MockError("StructGetNames on %r" % (s,))
            return list(s.keys())

        def b_String(env, v):
            if v is None:
                return "undefined"
            if isinstance(v, bool):
                return "1" if v else "0"
            if isinstance(v, float):
                if v == int(v):
                    return str(int(v))
                return ("%.2f" % v).rstrip("0").rstrip(".")
            if isinstance(v, (list, dict)):
                return json.dumps(v)
            return str(v)

        def b_JsonStringify(env, v, pretty):
            try:
                return json.dumps(v, ensure_ascii=False)  # text as it is (UTF-8), like json_stringify
            except (TypeError, ValueError):
                return ""

        def b_JsonParse(env, t):
            try:
                return _to_cat(json.loads(t))
            except (TypeError, ValueError):
                return None

        def b_StringCopy(env, t, i, n):
            i = int(i)
            return t[i - 1:i - 1 + int(n)]

        def b_StringToNumber(env, t, d):
            try:
                return float(str(t).strip())
            except ValueError:
                return d

        def b_StringStartsWith(env, t, s):
            return isinstance(t, str) and t.startswith(s)

        def b_Clamp(env, v, lo, hi):
            num(v, lo, hi)
            return max(lo, min(hi, v))

        def b_FileDataRead(env, k, d=None):
            if not (m.in_hub or m.player):
                raise MockError("FileData read before a save is loaded")
            return _to_cat(copy.deepcopy(m.files[k])) if k in m.files else d

        def b_FileDataWrite(env, k, v):
            if not (m.in_hub or m.player):
                raise MockError("FileData write before a save is loaded")
            m.files[k] = jrt(v)

        def b_ItemExists(env, i):
            return isinstance(i, str) and ((i in ITEMS and i not in m.unknown_items) or i in m.created_items)

        def b_ItemGetSize(env, i):
            if i in m.created_items:
                return [1.0, 1.0]
            if i not in ITEMS:
                return None
            return [float(ITEMS[i][0]), float(ITEMS[i][1])]

        def b_ItemGetStackLimit(env, i):
            if i not in ITEMS:
                raise MockError("ItemGetStackLimit on unknown %r" % (i,))
            return float(m.stack_limit(i))

        def b_ItemIsQuestItem(env, i):
            if i in m.created_items:
                return False
            return ITEMS[i][3]

        def b_ItemGetName(env, i):
            return m.item_names.get(i, "Name of " + i)

        def b_ItemGetSprite(env, i, where="inventory"):
            return float(100 + sorted(ITEMS).index(i)) if i in ITEMS else -1.0

        def b_ItemGetTracked(env, i):
            return [_to_cat(t) for t in m.tracked.get(i, [])]

        def b_InventoryAndStashItemCount(env, i):
            n = sum(item_units(l) for l in m.bag if l["item"] == i)
            n += sum(item_units(l) for p in m.stash for l in p if l["item"] == i)
            if m.count_lag <= 0:
                return float(n)
            # a game whose counts lag behind the bag by count_lag seconds (not documented either way);
            # changes are stamped when they happen (note_counts, every step)
            m.note_counts()
            h = m.count_hist.setdefault(i, [])
            now = S.time
            vis = h[0][1]
            for at, v in h:
                if at <= now - m.count_lag + 1e-9:
                    vis = v
            return float(vis)

        def b_InventoryItemCount(env, i):
            # the bag's share of the count above; it lags as much as that one does
            stash = sum(item_units(l) for p in m.stash for l in p if l["item"] == i)
            return max(0.0, b_InventoryAndStashItemCount(env, i) - stash)

        def b_LootTake(env, loot):
            if not m.inv_open:
                return False
            for i, l in enumerate(m.bag):
                if l is loot:
                    del m.bag[i]
                    return True
            if m.stash_open:
                for p in m.stash:
                    for i, l in enumerate(p):
                        if l is loot:
                            del p[i]
                            return True
            return False

        def b_InventoryAdd(env, loot):
            if not m.player:
                return False
            item = loot.get("item")
            if item not in ITEMS:
                return False
            w, h = ITEMS[item][0], ITEMS[item][1]
            if m.used_cells() + w * h > m.bag_cells:
                return False
            new = {k: copy.deepcopy(v) for k, v in loot.items() if k != "placement"}
            q = new.get("quantity", 1)
            new["quantity"] = float(max(1, min(q, m.stack_limit(item))))  # silently clamped
            if item in HOLDS and "container_amount" in new:
                new["container_amount"] = float(max(0, min(int(new["container_amount"]), m.stack_limit(HOLDS[item]))))
            if "durability" in new:
                new["durability"] = float(max(0, min(100, new["durability"])))
            m.bag.append(new)
            m.fire("item_acquired", item, new["quantity"])
            for hook in list(m.acquired_hooks):  # other mods' item_acquired handlers
                hook(m, new)
            return True

        def b_InventoryHasSpace(env, item, qty=1.0):
            # docs: simulates stacking and grid placement; unknown ids are false
            if item not in ITEMS:
                return False
            lim = m.stack_limit(item)
            room = sum(lim - l["quantity"] for l in m.bag if l["item"] == item and l["quantity"] < lim)
            if room >= qty:
                return True
            w, h = ITEMS[item][0], ITEMS[item][1]
            left = qty - room
            stacks = -(-int(left) // int(lim))
            return m.used_cells() + stacks * w * h <= m.bag_cells

        def b_CoopCallHost(env, name, args=None, cb=None):
            return S.call(m, name, args, cb)

        def b_CoopHandleCall(env, name, fn):
            m.handlers[MOD_ID + ":" + name] = fn
            return True

        def b_CoopStateSet(env, k, v):
            return S.state_set(m, k, v)

        def b_CoopStateGet(env, k, d=None):
            full = k if ":" in k else MOD_ID + ":" + k
            return _to_cat(copy.deepcopy(m.local_state[full])) if full in m.local_state else d

        def b_TimerCreate(env, sec, fn, repeat=False):
            m.timer_seq += 1
            m.timers[m.timer_seq] = {"sec": max(sec, 1.0 / 60.0), "left": max(sec, 1.0 / 60.0), "fn": fn, "repeat": repeat}
            return float(m.timer_seq)

        def b_TimerCancel(env, h):
            return m.timers.pop(int(h), None) is not None

        def b_EventAssignFunction(env, name, fn):
            m.events[name] = fn
            return True

        def b_FilterAssignFunction(env, name, fn):
            m.filters[name] = fn
            return True

        def b_SpriteGet(env, name):
            if name not in SPRITES:
                raise MockError("SpriteGet: unknown sprite %r (crashes in game)" % name)
            return float(SPRITES.index(name) + 1)

        def b_StashGetPage(env, p):
            # copies of the page's items; the shown page is what is on screen now
            if not isinstance(p, float) or p != int(p) or not (0 <= int(p) < len(m.stash)):
                return []
            return [copy.deepcopy(l) for l in m.stash[int(p)]]

        def b_InventoryGetItems(env):
            if not m.player:
                return []
            out = []
            for l in m.bag:
                it = l if m.inv_open else copy.deepcopy(l)
                it.setdefault("placement", "player inventory")
                out.append(it)
            return out

        def b_InventoryRemove(env, loot):
            # the item itself, or a copy with the same item, place and position
            if not m.player or not isinstance(loot, dict):
                return False
            for i, l in enumerate(m.bag):
                if l is loot or (l.get("item") == loot.get("item") and l.get("x") == loot.get("x") and l.get("y") == loot.get("y")):
                    del m.bag[i]
                    m.fire("item_removed", l.get("item"), l.get("quantity", 1.0))
                    return True
            return False

        def b_ItemCreate(env, i, cat="none"):
            assert isinstance(i, str) and i not in ITEMS, i
            m.created_items.add(i)
            return None

        def b_PlayerSetInputLocked(env, v):
            # the game's hold on the player's input; whether the inventory screen obeys it is not
            # documented, so the mock only records it
            if not m.player:
                return False
            v = bool(v)
            changed = v != m.input_locked
            m.input_locked = v
            return changed

        def b_MouseOverModUi(env, v):
            if v:
                m.over_mod_ui = 2
            return True

        def b_DrawSetFont(env, f):
            m.font = f
            return True

        def b_DrawResetFont(env):
            m.font = None
            return True

        def b_DrawText(env, x, y, text, col, alpha=1, scale=1, ha=0, va=0):
            m.texts.append((text, m.font))
            num(x, y, alpha, scale)
            colour(col)
            if not isinstance(text, str):
                raise MockError("DrawText text %r" % (text,))
            if not (0.05 <= scale <= 32):
                raise MockError("DrawText scale %r" % scale)
            m.draw_calls += 1

        def b_DrawRectangle(env, x1, y1, x2, y2, col, alpha=1, outline=False):
            num(x1, y1, x2, y2, alpha)
            colour(col)
            m.draw_calls += 1

        def b_DrawLine(env, x1, y1, x2, y2, col, alpha=1, width=1):
            num(x1, y1, x2, y2, alpha, width)
            colour(col)
            m.draw_calls += 1

        def b_DrawCircle(env, x, y, r, col, alpha=1, outline=False):
            num(x, y, r, alpha)
            colour(col)
            m.draw_calls += 1

        def b_DrawSpriteStretched(env, spr, f, x, y, w, h):
            num(spr, f, x, y, w, h)
            if spr < 0:
                raise MockError("drawing sprite -1")
            m.draw_calls += 1

        def b_DrawSpriteStretchedExt(env, spr, f, x, y, w, h, col, a):
            num(spr, f, x, y, w, h, col, a)
            if spr < 0:
                raise MockError("drawing sprite -1")
            m.draw_calls += 1

        def b_UiCacheBegin(env, key, w, h):
            num(w, h)
            if not (1 <= w <= 4096 and 1 <= h <= 4096):
                raise MockError("UiCacheBegin size")
            m.ui_caches[key] = (w, h)
            return True

        def b_UiCacheDraw(env, key, x=0, y=0, a=1):
            num(x, y)
            return key in m.ui_caches

        def b_ItemDragGet(env):
            return m.drag

        def b_ItemSetName(env, i, v):
            assert isinstance(v, str) and b_ItemExists(env, i), (i, v)
            m.item_names[i] = v

        def b_ItemSetDescription(env, i, v):
            assert isinstance(v, str) and b_ItemExists(env, i), (i, v)
            m.item_descs[i] = v

        def b_StringWidth(env, t, scale=1):
            m.widths.append((t, m.font))
            return float(len(t) * 8 * scale)

        def b_PointDistance(env, x1, y1, x2, y2):
            num(x1, y1, x2, y2)
            return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5

        def b_Min(env, *a):
            num(*a)
            return min(a)

        def b_Max(env, *a):
            num(*a)
            return max(a)

        def b_Floor(env, v):
            num(v)
            import math
            return float(math.floor(v))

        def b_Round(env, v):
            num(v)
            import math
            return float(math.floor(v + 0.5))

        import hashlib

        def b_StringSha1(env, t):
            return hashlib.sha1(t.encode("utf-8")).hexdigest()

        def b_Irandom(env, n):
            return float(S.rng.randint(0, int(n)))

        def b_ItemActionAdd(env, a, match="*"):
            m.actions.add((a, match))
            return True

        def b_ItemActionRemove(env, a, match="*"):
            m.actions.discard((a, match))
            return True

        def b_IsNumber(env, v):
            return isinstance(v, (int, float)) and not isinstance(v, bool)

        def b_CoopNotice(env, t, s=3):
            m.notices.append(t)
            return True

        def b_ModLog(env, t):
            if not isinstance(t, str):
                raise MockError("ModLog %r" % (t,))
            m.logs.append(t)
            return True

        def b_ShowMessage(env, t):
            m.notices.append("MSG " + str(t))

        def noop(*a):
            return None

        b = {
            "ModApiGetVersion": lambda env: 5.0,
            "ShowMessage": b_ShowMessage,
            "ModLog": b_ModLog,
            "CoopNotice": b_CoopNotice,
            "IsNumber": b_IsNumber,
            "IsString": lambda env, v: isinstance(v, str),
            "IsStruct": lambda env, v: isinstance(v, dict),
            "IsArray": lambda env, v: isinstance(v, list),
            "StructGet": b_StructGet,
            "StructSet": b_StructSet,
            "StructExists": b_StructExists,
            "StructGetNames": b_StructGetNames,
            "StructRemove": lambda env, s_, k: (s_.pop(k, None), None)[1] if isinstance(s_, dict) else None,
            "ArrayLength": lambda env, a: float(len(a)),
            "ArrayPush": lambda env, a, v: a.append(v),
            "ArrayContains": lambda env, a, v: any(x == v and type(x) is type(v) for x in a),
            "String": b_String,
            "StringLength": lambda env, t: float(len(t)),
            "StringCopy": b_StringCopy,
            "StringStartsWith": b_StringStartsWith,
            "StringToNumber": b_StringToNumber,
            "StringSha1": b_StringSha1,
            "JsonStringify": b_JsonStringify,
            "JsonParse": b_JsonParse,
            "Floor": b_Floor,
            "Round": b_Round,
            "Min": b_Min,
            "Max": b_Max,
            "Clamp": b_Clamp,
            "Irandom": b_Irandom,
            "PointDistance": b_PointDistance,
            "TimeGetHour": lambda env: 12.5,
            "TimeGetDay": lambda env: 3.0,
            "GameIsInHub": lambda env: m.in_hub,
            "GameIsInRaid": lambda env: False,
            "PlayerExists": lambda env: m.player,
            "InventoryIsOpen": lambda env: m.inv_open,
            "StashIsOpen": lambda env: m.stash_open,
            "FileDataRead": b_FileDataRead,
            "FileDataWrite": b_FileDataWrite,
            "ItemExists": b_ItemExists,
            "ItemGetSize": b_ItemGetSize,
            "ItemGetStackLimit": b_ItemGetStackLimit,
            "ItemIsQuestItem": b_ItemIsQuestItem,
            "ItemGetName": b_ItemGetName,
            "ItemGetSprite": b_ItemGetSprite,
            "ItemGetTracked": b_ItemGetTracked,
            "InventoryAndStashItemCount": b_InventoryAndStashItemCount,
            "InventoryItemCount": b_InventoryItemCount,
            "LootTake": b_LootTake,
            "InventoryAdd": b_InventoryAdd,
            "PlayerAddModifier": lambda env, i, s, v: True,
            "PlayerRemoveModifier": lambda env, i: True,
            "CoopCallHost": b_CoopCallHost,
            "CoopHandleCall": b_CoopHandleCall,
            "CoopStateSet": b_CoopStateSet,
            "CoopStateGet": b_CoopStateGet,
            "CoopIsActive": lambda env: S.in_session(m),
            "CoopIsHost": lambda env: (not S.in_session(m)) or S.host is m,
            "CoopGetLocalSlot": lambda env: float(m.co_slot if S.in_session(m) else 0),
            "CoopGetPlayerName": lambda env, slot: S.player_name(m, slot),
            "CoopGetSuccession": lambda env: S.succession(m),
            "CoopGetPlayerSteamId": lambda env, slot: S.steam_id(slot),
            "TimerCreate": b_TimerCreate,
            "TimerCancel": b_TimerCancel,
            "EventAssignFunction": b_EventAssignFunction,
            "InventoryHasSpace": b_InventoryHasSpace,
            "FilterAssignFunction": b_FilterAssignFunction,
            "FontLoad": lambda env, f, size, a=32, z=255: 1.0,
            "DrawSetFont": b_DrawSetFont,
            "DrawResetFont": b_DrawResetFont,
            "SpriteGet": b_SpriteGet,
            "LanguageGetCurrent": lambda env: m.lang,
            "LanguageAddStrings": lambda env, lang, path: 1.0,
            "ItemActionAdd": b_ItemActionAdd,
            "ItemActionRemove": b_ItemActionRemove,
            "MouseGuiX": lambda env: m.mouse[0],
            "MouseGuiY": lambda env: m.mouse[1],
            "MouseCheckButton": lambda env, b: m.mouse[2] if b == 1.0 else m.rmouse,
            "MouseOverModUi": b_MouseOverModUi,
            "PlayerSetInputLocked": b_PlayerSetInputLocked,
            "StashGetPage": b_StashGetPage,
            "StashPageCount": lambda env: float(len(m.stash)),
            "InventoryGetItems": b_InventoryGetItems,
            "InventoryRemove": b_InventoryRemove,
            "ItemCreate": b_ItemCreate,
            "ItemSetName": b_ItemSetName,
            "ItemSetDescription": b_ItemSetDescription,
            "ItemSetWeight": lambda env, i, v: None,
            "ItemSetPriceValue": lambda env, i, v: None,
            "ItemSetStackLimit": lambda env, i, v: None,
            "ItemSetSpriteInventory": lambda env, i, v: None,
            "SpriteLoad": lambda env, n, f: 1.0,
            "ItemDragGet": b_ItemDragGet,
            "DrawText": b_DrawText,
            "DrawRectangle": b_DrawRectangle,
            "DrawLine": b_DrawLine,
            "DrawCircle": b_DrawCircle,
            "DrawSpriteStretched": b_DrawSpriteStretched,
            "DrawSpriteStretchedExt": b_DrawSpriteStretchedExt,
            "StringWidth": b_StringWidth,
            "StringHeight": lambda env, t: 18.0,
            "UiCacheBegin": b_UiCacheBegin,
            "UiCacheEnd": noop,
            "UiCacheDraw": b_UiCacheDraw,
            "mb_left": 1.0,
            "mb_right": 2.0,
            "fa_left": 0.0,
            "fa_center": 1.0,
            "fa_right": 2.0,
            "fa_top": 0.0,
            "fa_middle": 1.0,
            "fa_bottom": 2.0,
        }
        return b

    @property
    def over_mod_ui_recent(self):
        return self.over_mod_ui > 0


def _to_cat(v):
    if isinstance(v, dict):
        s = catspeak.CatStruct()
        for k, x in v.items():
            s[k] = _to_cat(x)
        return s
    if isinstance(v, list):
        return [_to_cat(x) for x in v]
    if isinstance(v, int) and not isinstance(v, bool):
        return float(v)
    return v


class _NoShortCircuitEnv(catspeak.ModEnv):
    """`and` / `or` evaluate both sides: catches code that only works when they short-circuit
    (the game's Catspeak may not)."""


def _patch_no_short_circuit():
    orig = catspeak.ModEnv._ev_Logical

    def ev(self, node, frame):
        if type(self) is _NoShortCircuitEnv and node.op in ("and", "or"):
            what = "operand of '%s'" % node.op
            left = self._truth(self._eval(node.left, frame), frame, node, what)
            right = self._truth(self._eval(node.right, frame), frame, node, what)
            return (left and right) if node.op == "and" else (left or right)
        return orig(self, node, frame)

    catspeak.ModEnv._ev_Logical = ev
    # the evaluator dispatches through a table built at import: without this the patch never ran
    catspeak._DISPATCH[catspeak.Logical] = ev


_patch_no_short_circuit()
