"""python -I tests/test_factions.py   Each scenario runs with `and`/`or` short-circuiting and without."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from factiongame import CC, GA, OBJ, Game, Net, new_save  # noqa: E402
from zsgame import LB, ZsGame  # noqa: E402
EAGER = False
def game(s=None, **k):
    g = Game(s or new_save(), eager=EAGER, **k); g.hub(); return g
def join_ga(g):
    g.at(OBJ[0])
    if g.rep(GA) < 450: g.add_rep(GA, 450 - g.rep(GA))
    assert g.talk(GA) == (True, []); assert g.join(GA); g.frame(2)
def join_cc(g):
    g.at(OBJ[1]); assert g.talk(CC) == (True, []), g.talk(CC); assert g.join(CC); g.frame(2); assert g.save["files"]["joined_cc"] == 1
def both(**k):
    g = game(**k); join_ga(g)
    g.add_rep(CC, 70); join_cc(g); return g

# controls: the game alone really does block this
def test_control_vanilla_blocks_second_faction():
    g = game(mod=False); g.at(OBJ[0]); g.add_rep(GA, 100); assert g.join(GA)
    assert g.rep(CC) == 249; g.add_rep(CC, 300); assert g.rep(CC) == 249
    g.at(OBJ[1]); assert g.talk(CC)[0] is False
def test_control_vanilla_mall_overlap_and_zakov():
    s = new_save(); s["active"] = ["kill_assassins", "zakov_outpost_ga"]; s["progress"] = {"target_ga_mall_base": True, "zakov_outpost_cc": True}
    m = game(s, mod=False).raid(); assert m["mall"] == ["cc_base", "kill"] and m["zakov"] == "cc"

def test_real_save_to_both():
    g = game(); assert g.G["faction_joined"] == "" and not g.G["end_game_all_friends"]
    join_ga(g); assert abs(g.rep(CC) - 391.47) < 1e-6, g.rep(CC)
    g.away(); g.add_rep(CC, 20); assert g.rep(CC) > 411
    g.add_rep(CC, 40); join_cc(g)
    assert g.save["npc"] == ["find_convoy_ga", "cctv_camera"] and set(g.save["skins"]) >= {"joined_cc", "joined_ga"}
    g.add_rep(GA, 900); g.add_rep(CC, 900); assert g.rep(GA) == g.rep(CC) == 1000
def test_other_order():
    g = game(new_save(cc=500)); g.at(OBJ[1]); assert g.join(CC); g.frame(2); g.hub(); g.add_rep(GA, 100); g.at(OBJ[0])
    assert g.talk(GA) == (True, []) and g.join(GA); g.frame(2); assert g.save["files"] == {"joined_ga": 1, "joined_cc": 1}
def test_below_450_cannot_join():
    g = game(); join_ga(g); g.at(OBJ[1]); row, why = g.talk(CC); assert row and why == ["450"] and not g.join(CC)
def test_no_join_row_once_joined():
    g = both(); g.at(OBJ[1]); assert g.talk(CC)[0] is False; g.hub(); g.at(OBJ[0]); assert g.talk(GA)[0] is False
    g = game(); join_ga(g); assert g.talk(GA)[0] is False
def test_not_joined_is_vanilla():
    g = game(); g.add_rep(GA, 900); assert g.rep(GA) == 599 and g.G["faction_joined"] == "" and not g.G["end_game_all_friends"]
def test_unjoined_cap_kept():
    g = game(); join_ga(g); g.away(); g.add_rep(CC, 900); assert g.rep(CC) == 599, g.rep(CC)
def test_losses_put_back():
    for g in (game(), both()):
        a, b = g.rep(GA), g.rep(CC)
        for _ in range(50): g.add_rep(GA, -1); g.add_rep(CC, -1)
        assert (g.rep(GA), g.rep(CC)) == (a, b)
def test_old_save_rescued():
    for j, o in ((GA, CC), (CC, GA)):
        s = new_save(ga=700, cc=700, joined=j); s["rep"][o] = 120; g = game(s); assert g.rep(o) == 260 and g.rep(j) == 700
        g.add_rep(o, 30); assert g.rep(o) == 290
def test_uniform_follows_armor():
    g = both(); g.away()
    for armor, want in (("ga_armor", True), ("cc_armor", True), ("", False)):
        g.player["armor_now"] = armor; g.frame(2); assert g.uniform() is want, armor
    assert g.G["faction_joined"] in (GA, CC)
def test_reload_rooms_and_save_near_leader():
    g = both(); 
    for early in (False, True): g.leave(); g.hub(early); assert g.G["faction_joined"] in (GA, CC); g.add_rep(CC, 5)
    g = game(); join_ga(g); g.at(OBJ[1]); g.faction_save(); assert g.save["joined"] == ""
    h = Game(g.save, eager=EAGER); h.hub(); assert h.G["faction_joined"] == GA; h.leave(); assert h.save["joined"] == GA
def test_saves_do_not_mix():
    g = both(); g.leave(); 
    for early in (True, False):
        g.save = new_save(); g.hub(early); assert g.save["files"] == {} and g.G["faction_joined"] == "", g.save
        assert not g.G["end_game_all_friends"]
def test_remove_mod():
    g = both(); g.leave(); h = Game(g.save, mod=False); h.hub(); assert h.G["faction_joined"] in (GA, CC) and not h.G["end_game_all_friends"]
    r = dict(h.G["rep"]); h.add_rep(GA, 1); h.add_rep(CC, 1); assert all(h.rep(f) >= r[f] for f in r)
def ending_raid(g):
    g.raid(); g.inst.append({"o": "obj_quest_end_game", "x": 0., "y": 0.}); g.frame(1)
def test_ending_not_polluted():
    g = both(); assert g.G["end_game_all_friends"] is True; ending_raid(g); assert g.G["end_game_all_friends"] is False
    g.inst.pop(); g.frame(5); assert g.G["end_game_all_friends"] is False   # culled when far: still off
    g.save_choice(32); assert g.save["all_friends"] is False; g.hub(); g.frame(2); assert g.G["end_game_all_friends"] is True
    g.leave(); assert g.save["all_friends"] is False
def test_last_quest_does_not_block_second_side():
    s = new_save(ga=700, joined=GA); s["active"] = ["last_quest"]; g = game(s); g.away(); g.add_rep(CC, 60); assert g.rep(CC) > 451; join_cc(g)
def test_leader_sees_own_faction_without_cap_lift():
    # the game re-reads the flag from the save whenever an NPC is created: beside a leader their own gains must not need it
    g = both(); g.player["armor_now"] = "ga_armor"; g.away(); g.at(OBJ[1]); g.G["end_game_all_friends"] = False
    r = g.rep(CC); g.add_rep(CC, 30); assert g.rep(CC) == r + 30
def test_all_friends_ending_untouched():
    s = new_save(joined=GA, ga=1000, cc=1000); s["choice"], s["all_friends"] = 35, True; g = game(s); g.frame(40); assert g.G["end_game_all_friends"] is True
    g.fire("mod_unload"); assert g.G["end_game_all_friends"] is True
def test_all_friends_chosen_later():
    g = both(); g.leave(); g.save["choice"], g.save["all_friends"] = 35, True; g.hub(); g.fire("mod_unload"); assert g.G["end_game_all_friends"] is True
def test_unload():
    g = both(); assert g.G["end_game_all_friends"]; g.fire("mod_unload"); assert g.G["end_game_all_friends"] is False
def test_zakov():
    for a, d, w in (("ga", "cc", "site"), ("cc", "ga", "site"), (None, "cc", "cc"), (None, "ga", "ga"), ("ga", None, "site")):
        s = new_save(); s["active"] = ["zakov_outpost_" + a] if a else []; s["progress"] = {"zakov_outpost_" + d: True} if d else {}
        g = game(s); m = g.raid(); assert m["zakov"] == w, (a, d, m); assert g.G["quest_line_progress"] == s["progress"]
def test_mall_every_combination():
    for x in (None, "place_CCTV_mall", "target_ga_mall_base", "DONE"):
        for y in (None, "kill_assassins", "DONE"):
            s = new_save(); s["active"] = [q for q in (x, y) if q and q != "DONE"]
            if x == "DONE": s["progress"]["target_ga_mall_base"] = True
            if y == "DONE": s["progress"]["kill_assassins"] = True
            g = game(s); m = g.raid(); want = 0 if not (x or y) else 1
            assert len(m["mall"]) == want, (x, y, m["mall"])
            if x == "place_CCTV_mall" and y != "kill_assassins": assert m["mall"] == ["cctv"]
            elif x == "target_ga_mall_base" or y == "kill_assassins": assert m["mall"] == ["kill"]
            if y == "kill_assassins": assert m["assassins"]
            assert m["targets"] == sorted(s["active"]) and sorted(e["id"] for e in g.G["quest_state"] if e["id"]) == sorted(s["active"])
            assert g.G["quest_line_progress"] == s["progress"]
def squad(*players, mods=None):
    """One machine per (active, done) pair, in the hideout together."""
    net, gs = Net(), []
    for i, (act, done) in enumerate(players):
        s = new_save(); s["active"] = list(act); s["progress"] = {q: True for q in done}
        g = Game(s, eager=EAGER, mod=mods[i] if mods else True); net.add(g); gs.append(g)
    for g in gs: g.hub()
    for _ in range(40):
        for g in gs: g.frame()
    return net, gs
def squad_raid(net, gs):
    net.desc = net.descriptor(); ms = [g.raid() for g in gs]
    for g, m in zip(gs, ms):
        assert g.G["quest_line_progress"] == g.save["progress"], g.G["quest_line_progress"]
        assert [e["id"] for e in g.G["quest_state"] if e["id"]] == g.save["active"]
        assert m["gen_after"] == (net.desc["qlp"], net.desc["qs"])   # the hidden flags are back in the squad's list
    return ms
Q = ["place_CCTV_mall", "target_ga_mall_base", "kill_assassins"]
def test_coop_same_single_building_every_combination():
    for n in range(64):
        act, done = [q for i, q in enumerate(Q) if n >> i & 1], [q for i, q in enumerate(Q) if n >> (i + 3) & 1]
        a, b = squad_raid(*squad(([], done), (act, [])))
        assert a["mall"] == b["mall"] and a["targets"] == b["targets"] == sorted(act), (act, done, a, b)
        assert len(a["mall"]) == (1 if act or set(done) & set(Q[1:]) else 0), (act, done, a["mall"])
        if Q[1] in act or Q[2] in act: assert a["mall"] == ["kill"]
        elif Q[0] in act: assert a["mall"] == ["cctv"]
        assert a["assassins"] == b["assassins"] == (Q[2] in act)
def test_coop_zakov():
    z = ["zakov_outpost_ga", "zakov_outpost_cc"]
    for n in range(16):
        act, done = [q for i, q in enumerate(z) if n >> i & 1], [q for i, q in enumerate(z) if n >> (i + 2) & 1]
        a, b = squad_raid(*squad((done and [] or act, done), (act, [])))
        assert a["zakov"] == b["zakov"], (act, done, a, b)
        if act: assert a["zakov"] == "site", (act, done, a)
CLASH = ([Q[2]], [Q[1]])
def test_coop_someone_without_mod():
    for mods in ((True, False), (False, True)):
        a, b = squad_raid(*squad(CLASH, CLASH, mods=mods)); assert a["mall"] == b["mall"] == ["cc_base", "kill"], (mods, a, b)
def test_coop_player_leaves_or_joins():
    net, gs = squad(CLASH, CLASH, ([], []), mods=(True, True, False)); assert net.state["map_rule"] == 0
    net.drop(gs.pop())
    for _ in range(20): gs[0].frame()
    assert all(m["mall"] == ["kill"] for m in squad_raid(net, gs))
    h = Game(new_save(), mod=False); net.add(h); gs[0].frame(40); assert net.state["map_rule"] == 1   # mid-raid: unchanged
    h.hub(); gs[0].hub(); gs[0].frame(40); assert net.state["map_rule"] == 0
def test_coop_rejoin_mid_raid():
    for mods, want in (((True, True), ["kill"]), ((True, False), ["cc_base", "kill"])):
        for early in (False, True):       # the guest drops during the raid / while the map is being made
            net, gs = squad(CLASH, CLASH, mods=mods); net.desc = net.descriptor(); host, guest = gs
            if early:
                gen = host.generate
                def drop(i, gen=gen, net=net, guest=guest):
                    if i["state"] == 5 and guest in net.games: net.drop(guest)
                    gen(i)
                host.generate = drop
            m = host.raid()
            if not early: net.drop(guest)
            assert net.state == {}  or early
            host.frame(20); back = Game(guest.save, eager=EAGER); back.hub(); net.add(back)
            assert back.raid()["mall"] == m["mall"] == want, (mods, early, m)
            host.hub(); host.frame(20); back.hub(); back.frame(20); host.frame(20); assert net.state["map_rule"] == 1
def test_coop_other_rule_version():
    net, gs = squad(CLASH, CLASH, mods=(True, False)); net.pstate[1] = {"map_rule": 99.0}
    gs[0].frame(40); assert net.state["map_rule"] == 0
def test_coop_unload_turns_it_off():
    for i in (0, 1):
        net, gs = squad(CLASH, CLASH); assert net.state["map_rule"] == 1
        gs[i].fire("mod_unload"); gs[i].hooks.clear(); gs[i].events.clear()
        if i: gs[0].frame(40)
        assert net.state["map_rule"] == 0
def test_stands_down_on_patched_game():
    s = new_save(joined=GA, ga=700); g = game(s, patched=True); g.frame(5)
    assert not g.G["end_game_all_friends"] and any("patched by Dual Factions" in l for l in g.logs)

THIRD = "Somebody else's faction"
def test_foreign_faction_left_alone():
    for files in ({}, {"joined_ga": 1}, {"joined_ga": 1, "joined_cc": 1}):
        for at_load in (True, False):
            s = new_save(ga=700, cc=100, joined=THIRD if at_load else (GA if files else "")); s["files"] = dict(files)
            g = game(s); g.hub(); g.away(); g.frame(3); cc0 = g.rep(CC)
            if at_load: assert cc0 == 100, (files, cc0)                 # not raised to 260
            g.G["faction_joined"] = THIRD; g.frame(3)
            assert g.G["faction_joined"] == THIRD and not g.G["end_game_all_friends"], (files, at_load)
            g.add_rep(GA, -50); assert g.rep(GA) == 650, (files, at_load, g.rep(GA))   # hostility is the other mod's business
            for o in OBJ[:2]: g.at(o); assert g.G["faction_joined"] == THIRD, (files, o)
            g.leave(); assert g.save["joined"] == THIRD
            assert sum("hands off" in l for l in g.logs) == 1, g.logs
def test_foreign_faction_left_again():
    s = new_save(ga=700, cc=700, joined=GA); s["files"] = {"joined_ga": 1}; g = game(s); g.hub(); g.away()
    g.G["faction_joined"] = THIRD; g.frame(3); g.G["faction_joined"] = ""; g.frame(3)
    assert g.G["faction_joined"] == GA and g.G["end_game_all_friends"]
    g.add_rep(CC, -50); assert g.rep(CC) == 700

# ZS+
def zs(files=None, joined="", old=False, named=False, mod=True, ga=700, cc=700, lb=700., **dual):
    s = new_save(ga=ga, cc=cc, joined=joined); s["files"] = dict(files or {}); s["rep"][LB] = lb; s.update(dual)
    g = ZsGame(s, eager=EAGER, old=old, named=named, mod=mod); g.hub(); g.away(); return g
def test_control_zs_alone_is_exclusive():
    g = zs(mod=False); assert g.join(LB) and not g.join(GA); g.frame(90); assert g.rep(GA) == g.rep(CC) == 249
def test_zs_all_three_in_any_order():
    import itertools
    for order in itertools.permutations((GA, CC, LB)):
        g = zs()
        for f in order:
            assert g.join(f), (order, f)
            g.frame(90)
            if f != LB: assert g.save["files"][{GA: "joined_ga", CC: "joined_cc"}[f]] == 1, (order, f)   # at once, not on the next load
        for _ in range(3):      # raids and reloads
            assert all(g.member(f) for f in order), order
            g.raid(); g.frame(90); g.leave(); g.hub(); g.frame(90)
        assert g.save["files"]["joined_ga"] == g.save["files"]["joined_cc"] == 1 and g.G["faction_joined"] == LB
        assert [g.rep(f) for f in order] == [700] * 3, order
        g.add_rep(GA, 250); assert g.rep(GA) == 950
        assert not g.G["end_game_all_friends"]
def test_zs_takes_over_an_old_save():
    for files, j in (({"joined_ga": 1, "joined_cc": 1}, GA), ({"joined_ga": 1, "joined_cc": 1}, CC), ({"joined_ga": 1, "joined_cc": 1}, ""), ({"joined_cc": 1}, LB)):
        g = zs(files, joined=j); g.frame(3)
        assert g.member(CC) and g.member(GA) == ("joined_ga" in files) and g.G["faction_joined"] == (j or GA), (files, j)
        assert g.join(LB) or j == LB
        g.leave(); g.hub(); g.frame(90); assert g.member(CC) and g.member(LB) and g.rep(CC) == 700
def test_zs_members_known_to_zs_only_are_learnt():
    g = zs(joined=LB, dual_ga=True, dual_cc=False, dual_lb=True); g.frame(3); assert g.save["files"] == {"joined_ga": 1, "zs": 1}
def test_zs_leaders_do_not_change_the_faction():
    g = zs({"joined_ga": 1}, joined=GA)
    for o in OBJ[:2]: g.at(o); assert g.G["faction_joined"] == GA
def test_zs_slow_load_loses_nothing():
    g = zs({"joined_ga": 1, "joined_cc": 1}, joined=GA); assert g.join(LB)
    for _ in range(3):
        g.leave(); g.now += 9000; g.hub(); g.now += 9000; g.frame(90)
        assert all(g.member(f) for f in (GA, CC, LB)) and g.rep(GA) == g.rep(CC) == 700
def test_zs_old_version_left_alone():
    g = zs({"joined_ga": 1}, joined=LB, old=True); g.frame(90); assert g.G["faction_joined"] == LB and g.rep(GA) == 249
    assert "zsmp_dfc" not in g.G and any("hands off" in l for l in g.logs)
def test_zs_unload_gives_the_answer_back():
    g = zs({"joined_ga": 1}, joined=GA); assert g.allowed(); g.fire("mod_unload"); g.hooks.clear(); g.events.clear(); g.frame(2); assert not g.allowed()
def zs_squad(*mods):
    net, gs = Net(), []
    for m in mods:
        s = new_save(ga=700, cc=700, joined=GA); s["files"] = {"joined_ga": 1, "joined_cc": 1}; s["active"], s["progress"] = list(CLASH[0]), {q: True for q in CLASH[1]}
        g = ZsGame(s, mod=m, eager=EAGER); net.add(g); g.hub(); gs.append(g)
    for _ in range(40): [g.frame() for g in gs]
    return net, gs
def test_zs_maps():
    for mods, want in (((True,), True), ((True, True), True), ((True, False), False), ((False, True), False)):
        net, gs = zs_squad(*mods)
        if any(mods) and mods[0]: assert net.state["map_rule"] == (2 if want else 0), mods
        net.desc = net.descriptor()
        for g in gs:
            m = g.raid(); assert g.asked == [want] * 2, (mods, g.slot, g.asked)
            if want: assert m["mall"] == ["kill"], (mods, m)      # also if ZS+'s answer ran out at that moment
        for g, m in zip(gs, mods):
            if m: g.frame(3); assert g.allowed()
def test_zs_rival_cut_is_undone():
    for j, files in ((LB, {}), (GA, {"joined_ga": 1}), (CC, {"joined_cc": 1})):
        for mods in ((True,), (True, True), (True, False), (False, True)):
            net, gs = Net(), []
            for m in mods:
                s = new_save(ga=700, cc=700, joined=j); s["files"] = dict(files); s["rep"][LB] = 550.
                g = ZsGame(s, mod=m, eager=EAGER); g.every = 1; net.add(g); g.hub(); gs.append(g)
            for _ in range(40): [g.frame() for g in gs]
            net.desc = net.descriptor()
            for g, m in zip(gs, mods):
                g.raid(); g.now += 1500; g.frame(30); g.leave(); g.now += 5000; g.hub(); g.frame(90)
                if m: assert (g.rep(GA), g.rep(CC), g.rep(LB)) == (700, 700, 550) and g.save["rep"][GA] == 700, (j, mods, g.slot, g.G["rep"])
                else: assert 249 in g.G["rep"].values()       # control
def test_zs_other_drops_stay():
    g = zs({"joined_ga": 1}, joined=GA); g.faction_set_rep("Player", GA, 100.); assert g.rep(GA) == 100
def test_zs_removed_after_the_left_behind():
    g = zs({"joined_ga": 1, "joined_cc": 1}, joined=GA); assert g.join(LB); g.frame(3); s = g.save; g.leave(); assert s["joined"] == LB
    h = game(s); h.away(); assert h.G["faction_joined"] in (GA, CC); h.add_rep(GA, -50); assert h.rep(GA) == 700
    h.leave(); k = ZsGame(s, eager=EAGER); k.hub(); k.frame(90); assert all(k.member(f) for f in (GA, CC, LB))      # and back
def test_zs_gone_again():
    g = zs({"joined_ga": 1, "joined_cc": 1}, joined=GA); s = g.save; g.leave(); s["rep"].pop(LB)
    h = game(s); h.at(OBJ[1]); assert h.G["faction_joined"] == CC and h.G["end_game_all_friends"]

if __name__ == "__main__":
    bad = n = 0
    for EAGER in (False, True):
        for name, f in list(globals().items()):
            if name.startswith("test_"):
                n += 1
                try: f()
                except Exception: bad += 1; print("FAIL", name, "eager" if EAGER else ""); traceback.print_exc(limit=-2)
    print(f"{n - bad}/{n} passed"); sys.exit(bad > 0)
