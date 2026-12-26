import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _os.path.join(_here, '..'))
_sys.path.insert(0, _os.path.join(_here, '..', '..', 'tests'))
import sys, random, json, itertools, traceback
from zsmock import *
from test_mod import Base, cell, page_btn, TAB, squad_units
import catspeak

rng = random.Random(7)
VALS = [None, 0.0, -1.0, 1.0, 2.5, 1e300, -1e300, True, False, "", "x", "bandage", "ak74", "long_pole", "quest_doc", "nope", [], [1.0], ["a"], [None], [{}], {}, {"item": "bandage"}, {"item": 5.0}, {"t": 1.0, "u": "a", "q": "z"}, [[1.0]], [{"t": None, "u": None, "q": None}]]

def mk():
    s = Session()
    host = Machine("Host", s); host.fire("enter_hub")
    g = Machine("G1", s); g.fire("enter_hub")
    s.run(1.0); s.start(host, [g]); s.run(2.0)
    # put something in the stash, held and unheld
    host.open_stash(); host.frame()
    loot = host.give("ak74"); host.fire("item_action", loot, "shared_stash_coop.put")
    loot = host.give("bandage", 3); host.fire("item_action", loot, "shared_stash_coop.put")
    s.run(1.0)
    return s, host, g

s, host, g = mk()
lid = host.g("ss_led")["lid"]
errs = {}
for k in ["put", "take", "done", "move", "sync", "zzz", None, 5.0]:
    keys = {"put": ["loot", "page", "x", "y"], "take": ["u"], "done": ["u", "t", "q"], "move": ["u", "page", "x", "y"], "sync": ["pend", "rcpt"]}.get(k, ["u"])
    for trial in range(400):
        a = {"lid": lid, "cid": rng.choice(["c1", "c2", host.g("ss_client")["cid"]]), "o": "o%d" % rng.randint(0, 50), "k": k}
        for kk in keys:
            if rng.random() < 0.85:
                v = rng.choice(VALS)
                if kk == "loot" and rng.random() < 0.6:
                    v = {"item": rng.choice(["bandage", "ak74", "quest_doc", "long_pole", "zz", 3.0, None]), "quantity": rng.choice(VALS), "durability": rng.choice(VALS)}
                if kk == "u" and rng.random() < 0.6:
                    v = float(rng.randint(-1, 4))
                a[kk] = v
        try:
            r = host.env.call("SsHandleOp", 1.0, jrt(a))
        except Exception as e:
            key = (type(e).__name__, str(e).split("\n")[0][:160])
            if key not in errs:
                errs[key] = a
for k, v in errs.items():
    print(k, "\n   ", v)
print("done", len(errs))
