import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _os.path.join(_here, '..'))
_sys.path.insert(0, _os.path.join(_here, '..', '..', 'tests'))
import sys, json
import zsmock
from test_mod import Base
class T(Base):
    def runTest(self): pass
t = T(); 
s, host, (g,) = t.coop()
t.fill(host)
led = host.files["ledger"]
n_entries = sum(len(p) for p in led["pages"])
base = len(json.dumps(led, ensure_ascii=False, separators=(",", ":")).encode())
h = host.handlers["shared_stash_coop:op"]
for c in range(20):
    cid = "c%08x%08x" % (c * 7919, c * 104729)
    for k in range(64):
        o = "o%08x%08x%04d" % (c, k * 31, k)
        r = host.env.call(h, 1.0, {"lid": led["lid"], "cid": cid, "o": o, "k": "put", "page": 0.0, "x": -1.0, "y": -1.0,
                                     "loot": {"item": "ammo_545", "quantity": 30.0, "durability": 100.0}})
led = host.files["ledger"]
full = len(json.dumps(led, ensure_ascii=False, separators=(",", ":")).encode())
print("entries", n_entries, "ledger bytes, full stash:", base, "plus receipts of", len(led["cl"]), "players x", max(len(v["r"]) for v in led["cl"].values()), ":", full)
print("one receipt:", json.dumps(next(iter(led["cl"].values()))["r"][0], separators=(",", ":")))
