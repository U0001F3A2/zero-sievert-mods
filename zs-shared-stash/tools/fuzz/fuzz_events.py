import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _os.path.join(_here, '..'))
_sys.path.insert(0, _os.path.join(_here, '..', '..', 'tests'))
import sys, random, traceback
from zsmock import *
from test_mod import Base, cell, page_btn, TAB, squad_units
rng = random.Random(3)
VALS = [None, 0.0, -1.0, 3.0, 2.5, 1e9, -1e9, True, False, "", "x", "shared_stash_coop:p", "shared_stash_coop:p9", "shared_stash_coop:p-1", "shared_stash_coop:p1.5", "shared_stash_coop:meta", "other:p1", "shared_stash_coop:pX", "shared_stash_coop.page1", "shared_stash_coop.page5", "shared_stash_coop.page0", "shared_stash_coop.page9", "shared_stash_coop.pageX", "shared_stash_coop.page", "shared_stash_coop.page2.5", [], {}, [1.0], {"lid": 5.0}]
errs = {}
for trial in range(300):
    s = Session(trial)
    h = Machine("H", s); h.fire("enter_hub")
    g = Machine("G", s); g.fire("enter_hub")
    s.run(1.0); s.start(h, [g]); s.run(1.0)
    g.open_stash(); g.frame(); g.click(*TAB)
    for m in (h, g):
        try:
            ev = rng.choice(["coop_state_changed", "stash_page_draw", "item_dropped_on_mod_ui", "item_action", "coop_session_started", "coop_session_ended", "map_generated"])
            n = {"coop_state_changed": 3, "stash_page_draw": 5, "item_dropped_on_mod_ui": 4, "item_action": 2, "coop_session_started": 1, "coop_session_ended": 1, "map_generated": 3}[ev]
            args = [rng.choice(VALS) for _ in range(n)]
            if ev == "item_dropped_on_mod_ui":
                args[0] = m.give("bandage", 2); args[2] = float(rng.randrange(1920)); args[3] = float(rng.randrange(1080))
            if ev == "item_action":
                args[0] = m.give("bandage", 2)
            if ev == "coop_session_started":
                args[0] = rng.choice([True, False])
            m.fire(ev, *args)
            # also write odd shared state on the guest's local copy, as a buggy host would
            if rng.random() < 0.5:
                k = rng.choice(["shared_stash_coop:meta", "shared_stash_coop:p0", "shared_stash_coop:p3"])
                v = rng.choice([None, 5.0, "x", [], {}, {"lid": "zz"}, {"lid": h.g("ss_led")["lid"]}, [[1.0, "bandage", 1.0, -1.0, 0.0, 0.0, 1.0, 1.0, ""]], [[1.0, "bandage", 1.0, -1.0, 7.5, -3.0, 20.0, 1.0, "h"]], [[None]], [["a"] * 9]])
                old = g.local_state.get(k)
                if v is None: g.local_state.pop(k, None)
                else: g.local_state[k] = v
                g.fire("coop_state_changed", k, old, v)
            s.run(1.0)
            g.click(*cell(rng.randrange(8), rng.randrange(11)))
            g.drag_mod(*cell(rng.randrange(8), rng.randrange(11)), *cell(rng.randrange(8), rng.randrange(11)))
            s.run(1.0)
        except Exception as e:
            key = (ev, type(e).__name__, str(e).split("\n")[0][:200])
            if key not in errs:
                errs[key] = args
                traceback.print_exc(limit=2)
for k, v in errs.items(): print(k, v)
print("done", len(errs))
