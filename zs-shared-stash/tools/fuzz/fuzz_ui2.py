import os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
_sys.path.insert(0, _os.path.join(_here, '..'))
_sys.path.insert(0, _os.path.join(_here, '..', '..', 'tests'))
import sys, random, traceback
from zsmock import *
from test_mod import Base, cell, page_btn, TAB, squad_units, TAKE_TRACKED
SWAP = (1694, 192)  # the removed Swap button: now a click on the panel header
import catspeak

ITEMS_L = ["bandage", "ammo_545", "bolts", "ak74", "armor_vest", "quest_doc", "long_pole"]

VIOL = []


def watch(m):
    """After every frame: the mod never claims the pointer over the grid while one of the game's
    items is under it (a press there would reach that item), unless it is the game's own drag
    begun on the panel (the second line of defence, which puts the item back)."""
    orig = m.frame

    def frame():
        orig()
        if m.inv_open and m.stash_open and m.over_mod_ui == 2 and m.stash_item_under_pointer() is not None:
            if not m.g("ss_gdrag_from_panel"):
                VIOL.append((m.name, m.stash_page, tuple(m.mouse)))
    m.frame = frame


def run(seed, steps=400):
    rng = random.Random(seed)
    s = Session(seed)
    ms = []
    for n in ("Host", "G1", "G2"):
        m = Machine(n, s, strict_and_or=rng.random() < 0.5)
        m.page_draw_late = rng.random() < 0.5
        watch(m)
        m.fire("enter_hub")
        ms.append(m)
    s.run(1.0)
    s.start(ms[0], ms[1:])
    s.run(1.0)
    log = []
    for step in range(steps):
        m = rng.choice(ms)
        a = rng.randrange(23)
        log.append((m.name, a))
        if a == 0: m.open_stash(); m.frame()
        elif a == 1: m.open_trader(); m.frame()
        elif a == 2: m.close_inventory(); m.frame()
        elif a == 3: m.click(*TAB)
        elif a == 4: m.click(*page_btn(rng.randrange(5)))
        elif a == 5:
            m.click(*cell(rng.randrange(8), rng.randrange(11)))
        elif a == 6:
            m.drag_mod(*cell(rng.randrange(8), rng.randrange(11)), *rng.choice([cell(rng.randrange(8), rng.randrange(11)), page_btn(rng.randrange(5)), (100, 100), TAB]))
        elif a == 7:
            it = rng.choice(ITEMS_L)
            loot = m.give(it, rng.choice([1, 3, 50, 120]))
            m.drop_on(loot, *rng.choice([cell(rng.randrange(8), rng.randrange(11)), page_btn(rng.randrange(5)), TAB, (1210, 170), (100, 100)]))
        elif a == 8:
            it = rng.choice(ITEMS_L)
            loot = m.give(it, rng.choice([1, 3, 50]))
            m.fire("item_action", loot, "shared_stash_coop.put")
        elif a == 9:
            m.click(*TAKE_TRACKED)
            m.tracked[rng.choice(ITEMS_L)] = [{"kind": "craft", "makes": "x", "need": float(rng.randint(1, 20))}]
        elif a == 10: m.click(*SWAP)
        elif a == 11: s.run(rng.choice([0.2, 1.0, 3.0]))
        elif a == 12:
            if rng.random() < 0.3:
                s.drop_request_next = 1
            elif rng.random() < 0.5:
                s.drop_reply_next = 1
            else:
                s.end_session_after_handler_next = 1
        elif a == 13:
            if rng.random() < 0.2:
                s.end(); s.run(0.5)
                h = rng.choice(ms); gs = [x for x in ms if x is not h and x.player]
                if h.player:
                    s.start(h, gs); s.run(0.5)
        elif a == 14:
            if rng.random() < 0.15:
                m.save()
            elif rng.random() < 0.15:
                m.crash(); s.run(0.5)
                if not s.active and m.player:
                    pass
        elif a == 15:
            if rng.random() < 0.2:
                m.to_menu(); s.run(0.5); m.load_save(); s.run(0.5)
        elif a == 16:
            # mouse moves without click during own drag
            m.mouse = [float(rng.randrange(1920)), float(rng.randrange(1080)), rng.random() < 0.5]
            m.frame()
        elif a == 17:
            m.stash_open = False; m.frame()
        elif a == 18:
            m.in_hub = rng.random() < 0.8; m.frame(); s.run(0.5); m.in_hub = True
        elif a == 19:
            m.bag_cells = rng.choice([1, 8, 88]); s.run(0.5)
        elif a == 20:
            # the game shows another stash page (its tabs, or a key: no press seen by the mod)
            m.stash_page = rng.randrange(len(m.stash)); m.frame()
        elif a == 21:
            # an item lands on / leaves the shown stash page (shift-click, Take All, a drag away)
            pg = m.stash[m.stash_page]
            if pg and rng.random() < 0.5:
                pg.pop(rng.randrange(len(pg)))
            else:
                it = rng.choice(["bolts", "bandage", "ak74"])
                w, h = ITEMS[it][0], ITEMS[it][1]  # placed inside the 8 x 11 grid, as the game does
                pg.append({"item": it, "quantity": 1.0, "durability": 100.0,
                           "x": float(rng.randrange(8 - w + 1)), "y": float(rng.randrange(11 - h + 1)), "rotation": 0.0})
            m.mouse = [float(rng.randrange(1150, 1750)), float(rng.randrange(150, 950)), rng.random() < 0.3]
            m.frame(); m.frame()
        elif a == 22:
            m.page_draw = rng.random() < 0.8; m.frame()
        if not s.active and rng.random() < 0.1:
            h = ms[0]
            if all(x.player for x in ms):
                s.start(h, ms[1:]); s.run(0.5)
    s.run(5.0)
    return ms

errs = {}
for seed in range(int(sys.argv[1]), int(sys.argv[2])):
    try:
        ms = run(seed)
        for m in ms:
            for l in m.logs:
                if "handler error" in l:
                    errs.setdefault(("handler", l[:200]), seed)
    except Exception as e:
        key = (type(e).__name__, str(e).split("\n")[0][:200])
        if key not in errs:
            errs[key] = seed
            print("SEED", seed, key)
            traceback.print_exc(limit=3)
print("done", errs, "panel-over-item frames:", len(VIOL), VIOL[:5])
