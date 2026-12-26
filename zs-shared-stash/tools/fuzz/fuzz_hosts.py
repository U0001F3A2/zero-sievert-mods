"""Randomised conservation search (no crashes / save rollbacks: only network faults, session
end mid-op, guests leaving and rejoining, bag capacity changes, racing takes/moves/deposits).

Leaving is modelled per docs ("Events and Where They Fire": coop_session_ended fires on the machine
that left; session data is cleared afterwards), which zsmock's Session.leave does not do.
Usage: python -B fuzz_conservation.py <first_seed> <n_seeds>
"""
import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _os.path.join(_here, '..'))
_sys.path.insert(0, _os.path.join(_here, '..', '..', 'tests'))

import random
import sys

from zsmock import *  # noqa: E402,F401
from test_mod import Base, cell, page_btn, TAB, squad_units  # noqa: E402,F401

ITEMS_USED = ["bolts", "ammo_545", "bandage", "ak74", "armor_vest"]
STACKABLE = ("bolts", "ammo_545", "bandage")  # mostly durability 100, so deposits join stacks (v1.4)
JOINS = [0]


def leave(s, g):
    g.in_session = False
    g.fail_pending_calls()
    g.fire("coop_session_ended", "left")
    g.local_state = {}


class Runner(Base):
    def runTest(self):
        pass

    def one(self, seed, steps=80, n_guests=2, verbose=False):
        rnd = random.Random(seed)
        s, host, guests = self.coop(n_guests)
        s.rng.seed(seed)
        ms = [host] + guests
        for m in ms:
            m.bag_cells = 200
            for _ in range(4):
                it = rnd.choice(ITEMS_USED)
                q = {"bolts": rnd.randint(1, 50), "ammo_545": rnd.randint(1, 60), "bandage": rnd.randint(1, 5)}.get(it, 1)
                m.give(it, q, durability=(100 if (it in STACKABLE and rnd.random() < 0.75) else rnd.randint(10, 100)))
        total = {it: squad_units(ms, it) for it in ITEMS_USED}
        left = set()
        cur_guests = list(guests)
        log = []
        for step in range(steps):
            a = rnd.random()
            m = rnd.choice(ms)
            if a < 0.22:
                if m.bag:
                    loot = rnd.choice(m.bag)
                    self.open_shared(m)
                    m.click(*page_btn(rnd.randrange(5)))
                    m.fire("item_action", loot, "shared_stash_coop.put")
                    log.append((step, m.name, "put", loot["item"]))
            elif a < 0.44:
                pg = rnd.randrange(5)
                v = m.view(pg)
                if v:
                    e = rnd.choice(v)
                    self.open_shared(m)
                    m.click(*page_btn(pg))
                    m.click(*cell(int(e[4]), int(e[5])))
                    log.append((step, m.name, "take", e[0]))
            elif a < 0.54:
                pg = rnd.randrange(5)
                v = m.view(pg)
                if v:
                    e = rnd.choice(v)
                    self.open_shared(m)
                    m.click(*page_btn(pg))
                    if rnd.random() < 0.5:
                        m.drag_mod(*cell(int(e[4]), int(e[5])), *page_btn(rnd.randrange(5)))
                    else:
                        m.drag_mod(*cell(int(e[4]), int(e[5])), *cell(rnd.randrange(8), rnd.randrange(11)))
                    log.append((step, m.name, "move", e[0]))
            elif a < 0.60:
                s.drop_request_next = 1
                log.append((step, "net", "drop_req"))
            elif a < 0.66:
                s.drop_reply_next = 1
                log.append((step, "net", "drop_rep"))
            elif a < 0.70:
                s.end_session_after_handler_next = 1
                log.append((step, "net", "end_after_handler"))
            elif a < 0.76:
                g = rnd.choice(cur_guests)
                if s.active and g.in_session and g not in left:
                    leave(s, g)
                    left.add(g)
                    log.append((step, g.name, "leave"))
                elif s.active and g in left:
                    s.join(g)
                    left.discard(g)
                    log.append((step, g.name, "rejoin"))
            elif a < 0.82:
                m.bag_cells = rnd.choice([0, 1, 4, 8, 200])
                log.append((step, m.name, "bag", m.bag_cells))
            elif a < 0.88:
                if not s.active:
                    h = rnd.choice(ms)
                    others = [x for x in ms if x is not h]
                    s.start(h, others)
                    left.clear()
                    cur_guests[:] = others
                    log.append((step, "sess", "start", h.name))
                else:
                    s.end()
                    log.append((step, "sess", "end"))
            elif a < 0.92:
                it = rnd.choice(["bolts", "ammo_545", "bandage"])
                m.tracked[it] = [{"kind": "craft", "makes": "x", "need": float(rnd.randint(1, 120))}]
                self.open_shared(m)
                m.click(1500, 192)
                log.append((step, m.name, "tracked", it))
            elif a < 0.95:
                m.stack_override["bolts"] = rnd.choice([25, 50, 100])
                log.append((step, m.name, "stack", m.stack_override["bolts"]))
            s.latency = rnd.choice([0.05, 0.1, 0.5, 2.0])
            s.run(rnd.choice([0.1, 0.5, 1.0, 3.0]))
        # recover: everyone back with the same host, big bags
        s.drop_request_next = s.drop_reply_next = s.end_session_after_handler_next = 0
        s.latency = 0.1
        for m in ms:
            m.bag_cells = 10000
        ok = True
        for rnd_i in range(2):
            for h in ms:
                if s.active:
                    s.end()
                s.run(1.0)
                s.start(h, [x for x in ms if x is not h])
                s.run(2.0)
                pend_for_h = lambda: any(r["lid"] == h.g("ss_own_lid") for x in ms for r in x.journal())
                t0 = s.time
                while pend_for_h() and s.time - t0 < 300:
                    s.run(1.0)
                if pend_for_h():
                    ok = False
        if s.active:
            s.end()
        s.run(1.0)
        s.run(30.0)  # give-backs run every 5 s
        res = {it: squad_units(ms, it) for it in ITEMS_USED}
        holds = [e for x in ms for e in x.ledger_entries() if e["hc"] != ""]
        journals = {m.name: [(r["k"], r["st"]) for r in m.journal()] for m in ms}
        JOINS[0] += sum(1 for m in ms for x in m.logs if "onto stacks there" in x)
        bad = (res != total) or holds or any(journals.values()) or not ok
        if bad or verbose:
            print("seed", seed, "settled", ok, "total", total, "now", res)
            print("  holds", [(e["u"], e["hc"]) for e in holds])
            print("  journals", journals)
            if bad:
                print("  log", log)
        return not bad


if __name__ == "__main__":
    first = int(sys.argv[1])
    n = int(sys.argv[2])
    r = Runner()
    fails = []
    for sd in range(first, first + n):
        if not r.one(sd):
            fails.append(sd)
    print("seeds", first, "..", first + n - 1, "failures:", fails, "joins:", JOINS[0])
