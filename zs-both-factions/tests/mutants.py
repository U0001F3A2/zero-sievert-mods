"""python -I tests/mutants.py   Breaks the mod one way at a time; every break must fail the tests."""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); SRC = open(os.path.join(H, "..", "mod", "init.script"), encoding="utf-8").read()
M = [
 ("zs not found", "    if df_zs_found() { return df_zs_start(_cur) }\n", ""),
 ("zs not shared", "    if df_zs { return df_zs_share() }\n", "    if df_zs { return undefined }\n"),
 ("zs steered too", "    if df_zs { return df_zs_share() }\n", "    if df_zs { df_zs_share() }\n"),
 ("zs ga not handed over", 'if df_in_ga { StructSet(_joined, "ga", true) }', "if df_in_ga { }"),
 ("zs cc not handed over", 'if df_in_cc { StructSet(_joined, "cc", true) }', "if df_in_cc { }"),
 ("zs answer goes stale", '        StructSet(_answer, "t", _now())\n', ""),
 ("zs answer no", '        StructSet(_answer, "v", _on)\n', ""),
 ("zs maps without agreement", "df_zs_answer(!_making or (df_raid_rule == df_map_rule))", "df_zs_answer(true)"),
 ("zs answer no in raids", "(_state >= 0) and (_state < 20)", "(_state >= 0)"),
 ("zs map rule as without", "    df_map_rule = 2\n", ""),
 ("zs cut stays", "if (_new == 249) and (_old > 249) { df_set_rep(_faction, _old) }", ""),
 ("zs every drop undone", "if (_new == 249) and (_old > 249) {", "if _new < _old {"),
 ("zs cut of the left behind stays", "if !(df_is_pair(_faction) or (_faction == df_lb)) {", "if !df_is_pair(_faction) {"),
 ("zs gone is not noticed", "    if df_zs_left and (_cur == df_lb) { return false }\n", ""),
 ("zs gone without a note", '    if FileDataRead("zs", 0) != 1 { FileDataWrite("zs", 1) }\n', ""),
 ("zs faction stays empty", "    if _cur == \"\" {\n        if df_in_ga { df_api", "    if false {\n        if df_in_ga { df_api"),
 ("zs unload keeps answer", 'StructSet(_answer, "t", -1000000)', "0"),
 ("foreign overwritten", "        df_flag(false)\n        return undefined", "        df_flag(false)"),
 ("foreign keeps cap", "        df_flag(false)\n        return undefined", "        return undefined"),
 ("foreign rescue", "    if df_is_foreign(_cur) { return undefined }\n", ""),
 ("foreign losses undone", '    if df_is_foreign(df_api.variable_global_get("faction_joined")) { return undefined }\n', ""),
 ("foreign log repeats", "        df_foreign = true\n", ""),
 ("no cap lift", "df_flag(!df_ending)", "df_flag(false)"),
 ("flag ignores ending", "df_flag(!df_ending)", "df_flag(true)"),
 ("ending unlatched", "    if !df_ending {\n", "    df_ending = false\n    if true {\n"),
 ("ending never reset", "    df_ending = false\n    df_flag_mine", "    df_flag_mine"),
 ("losses stay", "if _new < _old {", "if false {"),
 ("no unjoined cap", "(_new > df_unjoined_max)", "(_new > 5000)"),
 ("no rescue GA", "if df_rep(df_ga) < df_rescue_rep", "if false"),
 ("no rescue CC", "if df_rep(df_cc) < df_rescue_rep", "if false"),
 ("GA leader missed", 'if df_close_to("obj_leader_faction1", _inst.x, _inst.y) { _leader = df_ga }', ""),
 ("CC leader missed", 'if df_close_to("obj_leader_faction2", _inst.x, _inst.y) { _leader = df_cc }', ""),
 ("own leader ignored", "if df_joined(_leader) { return _leader }", "if df_joined(_leader) { return _cur }"),
 ("uniform ignored", "if df_joined(_worn) { return _worn }", ""),
 ("cc not saved", 'FileDataWrite("joined_cc", 1)', ""),
 ("ga not saved", 'FileDataWrite("joined_ga", 1)', ""),
 ("no reload per room", "    df_ready = false\n    df_setup()", "    df_setup()"),
 ("no skin", "            _sync()", ""),
 ("flag mine kept over load", "    df_flag_mine = false     --", "    --"),
 ("unload leaves flag", "        df_unhide()\n        df_flag(false)", "        df_unhide()"),
 ("never unhide", "        StructSet(_h[0], _h[1], _h[2])", ""),
 ("zakov ga", 'df_hide_done("zakov_outpost_ga")', "0"),
 ("zakov cc", 'df_hide_done("zakov_outpost_cc")', "0"),
 ("zakov late", "if _state == 1 {", "if _state == 2 {"),
 ("mall cctv+kill", 'df_hide_active("place_CCTV_mall")', "0"),
 ("mall raid+kill", 'df_hide_active("target_ga_mall_base")', "0"),
 ("mall ga base", 'df_hide_done("kill_assassins")', "0"),
 ("mall cc base", 'df_hide_done("target_ga_mall_base")', "0"),
 ("mall late", "(_state == 12) or (_state == 13)", "(_state == 14)"),
 ("mall held to 14", "(_state == 12) or (_state == 13)", "(_state >= 12) and (_state <= 14)"),
 ("coop without agreement", 'if CoopIsActive() { return CoopStateGet("map_rule", 0) == df_map_rule }', ""),
 ("coop never", 'return CoopStateGet("map_rule", 0) == df_map_rule', "return false"),
 ("coop zakov once", 'if _state == 1 { _step = "zakov1" }', 'if _state == 1 { _step = "zakov0" }'),
 ("coop rejoin not told", 'CoopStateSet("map_rule", df_raid_rule)', "0"),
 ("coop rejoin told wrong", 'CoopStateSet("map_rule", df_raid_rule)', 'CoopStateSet("map_rule", df_map_rule)'),
 ("coop not latched", "if df_raid_rule == df_map_rule {", "if df_map_on() {"),
 ("coop missing player ignored", "{ _rule = 0 }", "{ }"),
 ("coop decided in raid", "if !GameIsInHub() {", "if false {"),
 ("coop guest decides", "        if CoopIsAuthority() {\n            let _slots", "        if true {\n            let _slots"),
 ("coop unload player", 'CoopPlayerStateSet("map_rule", 0)', ""),
 ("coop unload host", 'if CoopIsAuthority() { CoopStateSet("map_rule", 0) }', ""),
 ("mall cctv+raid", "if _cctv and (_kill or _raid)", "if _cctv and _kill"),
 ("mall own ga done", "if _ga_base and (_cctv or _raid or _kill)", "if _ga_base and (_cctv or _raid)"),
 ("mall own cc done", "(_cctv or _raid or _kill or _ga_base)", "(_kill or _ga_base)"),
 ("patched ignored", '_ok = df_stop("the game is patched', '_ok = df_log("the game is patched'),
 ("busy off", "    df_busy = true\n", "")]
def run(m):
    n, a, b = m
    if SRC.count(a) != 1: return n, "BAD MUTANT (%d matches)" % SRC.count(a)
    fd, p = tempfile.mkstemp(suffix=".script"); os.write(fd, SRC.replace(a, b).encode()); os.close(fd)
    try: r = subprocess.run([sys.executable, "-I", os.path.join(H, "test_factions.py")], env={**os.environ, "MOD_FILE": p}, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired: return n, "caught (hang)"
    finally: os.unlink(p)
    return n, "caught" if r.returncode else "SURVIVED"
if run(("baseline", "df_dead = false ", "df_dead = false "))[1] != "SURVIVED": sys.exit("the unbroken mod fails its tests: fix that first")
with ThreadPoolExecutor(6) as ex: R = list(ex.map(run, M))
for n, r in R:
    if not r.startswith("caught"): print(r, "-", n)
print(sum(r.startswith("caught") for _, r in R), "of", len(R), "caught")
