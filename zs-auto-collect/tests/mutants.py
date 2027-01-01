"""python -B tests/mutants.py   Breaks the mod one way at a time; every break must fail the tests."""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

H = Path(__file__).resolve().parent
SRC = (H.parent / "mod" / "init.script").read_text("utf8")
M = [
    ("flag set when the crate is made", "    let _inst = ac_api.instance_create_depth(", "    AcTake(_module.id)\n    let _inst = ac_api.instance_create_depth("),
    ("flag never set", "    AcUsed(_crate)\n    AcRemoveCrate(_inst)\n    if ( _new", "    AcRemoveCrate(_inst)\n    if ( _new"),
    ("crate stays", "    AcUsed(_crate)\n    AcRemoveCrate(_inst)\n    if ( _new", "    AcUsed(_crate)\n    if ( _new"),
    ("crate shown", '"visible", false)', '"visible", true)'),
    ("[F] in between ignored", "    if ( !_crate.extra and AcTaken(_crate.id, _crate.slot) ) {", "    if ( false ) {"),
    ("crate at the player's feet", "AC_AWAY = -2000 ", "AC_AWAY = 500 "),
    ("crate given out of reach", '    ac_api.variable_instance_set(_crate.inst, "x", ac_api.variable_instance_get(_player, "x"))\n', ""),
    ("bare items in the save", "ArrayPush(_list, { loot : _row })", "ArrayPush(_list, _row)"),
    ("one day too many", "_missed = _now - _last - 1", "_missed = _now - _last"),
    ("days without the option", "if ( (_missed < 1) or !AcMissedOn() )", "if ( _missed < 1 )"),
    ("option read nowhere", "and AcMissedOn() ) {\n            _module.extra", ") {\n            _module.extra"),
    ("owed for ever", "Max(0, AcOwes(_owed, _crate.id) - 1)", "AcOwes(_owed, _crate.id)"),
    ("no end to missed days", "Min(AcOwes(_owed, _id) + _missed, AC_OWED_MAX)", "AcOwes(_owed, _id) + _missed"),
    ("guest's raid forgotten", "{ ac_guest = true }", "{ }"),
    ("morning kept as a guest", '{ FileDataDelete("morning") }', "{ }"),
    ("guest writes the morning", "        if ( AcIsGuest() ) { return undefined }\n", ""),
    ("morning not kept", '    FileDataWrite("morning", _now)\n', ""),
    ("option not saved", '    _write(AC_ID, "missed_days", _on)\n', ""),
    ("settings read too early", "    return _f() == true\n", "    return true\n"),
    ("crate without items forever", "if ( _crate.wait > AC_CRATE_WAIT )", "if ( false )"),
    ("taken modules again", "if ( !AcTaken(_module.id, _module.slot) )", "if ( true )"),
    ("only one module", "        _job.key += 1\n        AcNextRow(_job, -(_job.row))", "        _job.key += 9\n        AcNextRow(_job, -(_job.row))"),
    ("no boxes", "{ _job.units += AcInto(_row, _rows) }", "{ }"),
    ("worn into boxes", '(StructGet(_row, "durability") == 100) and (AcData(_row) == "")', "true"),
    ("box over its limit", "Min(AC_BOX_MAX - _has, _src.quantity)", "_src.quantity"),
    ("stack over its limit", "Min(_limit - _dst.quantity, _src.quantity)", "_src.quantity"),
    ("worn stacks", 'if ( StructGet(_a, "durability") != StructGet(_b, "durability") ) { return false }', ""),
    ("own food stacks", "if ( AcOwn(_a) != AcOwn(_b) ) { return false }", ""),
    ("marked stacks", '(_data != "?") and (_data == AcData(_b))', "true"),
    ("empty badges count", 'if ( ArrayLength(StructGetNames(_badges)) == 0 ) { return "" }', ""),
    ("no turning", "while ( _turn < 2 )", "while ( _turn < 1 )"),
    ("turned but not told", "_row.rotation = _turn * 90", "_row.rotation = 0"),
    ("saved half pixel", "Floor((_row.x + 1) / AC_CELL)", "Floor((_row.x - 1) / AC_CELL)"),
    ("turned items on tabs", 'if ( StructGet(_row, "rotation") == 90 ) {', "if ( false ) {"),
    ("row left in the store", "        if ( AcPut(_tab, _row) ) {\n            ArrayDelete(_list, _job.row, 1)", "        if ( AcPut(_tab, _row) ) {"),
    ("new tab not written", '        _write("chest_" + String(_num), "items", [])\n', ""),
    ("unknown item's tab used", "if ( _s == undefined ) { return undefined }\n        let _w = _s[0]\n        let _h = _s[1]\n        if ( StructGet", "if ( _s == undefined ) { continue }\n        let _w = _s[0]\n        let _h = _s[1]\n        if ( StructGet"),
    ("emptied rows stay", "if ( !AcGood(_rows[_z]) ) { ArrayDelete(_rows, _z, 1) }", ""),
    ("store has no end", "if ( !AcPlace(_grid, _row) ) {\n                        _job.lost", "if ( false ) {\n                        _job.lost"),
    ("store doesn't stack", "                    AcOnto(_row, _before)\n", ""),
    ("no packing after a break", "if ( _job.fresh ) { ac_fresh = true }", ""),
    ("units forgotten after a break", "ac_units += _job.units", ""),
    ("runs with the inventory open", "return !InventoryIsOpen()", "return true"),
    ("guest not", "return !InventoryIsOpen()", "return !InventoryIsOpen() and (!CoopIsActive() or CoopIsAuthority())"),
    ("no retry after the inventory", "        ac_retry = 0        -- there may be room now\n", ""),
    ("no retry by time", "AC_RETRY = 600 ", "AC_RETRY = 60000 "),
    ("notice each try", "if ( (_left > 0) and (_job.fresh or (_job.units > 0)) )", "if ( _left > 0 )"),
    ("not saved", "        AcSave()\n        AcLog(", "        AcLog("),
    ("all in one frame", "AC_BUDGET = 250 ", "AC_BUDGET = 9999999 "),
    ("old crate kept over a visit", "AcEnterHub = func() {\n    ac_crate = undefined", "AcEnterHub = func() {"),
]


def run(m):
    name, a, b = m
    if SRC.count(a) != 1: return name, f"BAD MUTANT ({SRC.count(a)} matches)"
    fd, p = tempfile.mkstemp(suffix=".script"); os.write(fd, SRC.replace(a, b).encode()); os.close(fd)
    try:
        r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "unittest", "discover", "-f", "-s", str(H)], env={**os.environ, "MOD_FILE": p}, capture_output=True, timeout=90)
        return name, "caught" if r.returncode else "SURVIVED"
    except subprocess.TimeoutExpired: return name, "caught (hang)"
    finally: os.unlink(p)


if __name__ == "__main__":
    if run(("baseline", "AC_LOOK = 30 ", "AC_LOOK = 30 "))[1] != "SURVIVED": sys.exit("the unbroken mod fails its tests, or they did not run")
    with ThreadPoolExecutor(13) as ex: R = list(ex.map(run, M))
    for n, r in R:
        if not r.startswith("caught"): print(r, "-", n)
    print(sum(r.startswith("caught") for _, r in R), "of", len(R), "caught")
