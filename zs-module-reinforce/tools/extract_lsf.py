"""Extract the base-module bonus table from the game's gml_Script_lista_skill_factor (read-only).

Input: a disassembly listing of gml_Script_lista_skill_factor (lines "<offset>  <op> <args>", as
written by the dis3.js disassembler used for this project). Output, into tests/data/:
  lsf_table.json     {module: {level: [[sk_k index, "+=" or "=", value], ...]}}
  lsf_defaults.json  {sk_k index: [default value written before the module loop]}

How the game applies module bonuses (VM/data.win, game 1.5.1):
  * the defaults block (offsets < the slot loop) resets every sk_k[i] each Begin Step;
  * the slot loop (for i < array_length(sl_id); bid = sl_base_id[i]; if bid != -1 and
    base_get_occupied(i)) reads lvl_now = base_module_get_level(bid) and switches on bid, then on
    lvl_now == k (equality tests only). Each arm either adds to sk_k[i] (+=) or sets it (=).

Usage:  python -I tools/extract_lsf.py lista_skill_factor.dis [out_dir]
"""

import json
import os
import re
import sys


def parse(lines):
    ins = []
    for line in lines:
        m = re.match(r"\s*(\d+)\s+(\S+)\s*(.*)", line)
        if m:
            ins.append((int(m.group(1)), m.group(2), m.group(3).strip()))
    return ins


def find_loop(ins):
    """Offsets of the slot loop: (loop start, switch start, loop end)."""
    start = switch = end = None
    for k, (o, op, a) in enumerate(ins):
        if start is None and op == "pushglb.v" and "var:sl_id" in a:
            start = ins[k - 2][0] if k >= 2 else o
        if start is not None and switch is None and op == "call.i" and "gml_Script_base_module_get_level" in a:
            switch = ins[k + 2][0]
        if start is not None and op == "exit.i":
            end = o
            break
    assert start and switch and end, "slot loop not found"
    return start, switch, end


def extract(ins):
    loop_start, switch_at, loop_end = find_loop(ins)
    # switch on bid: dup.v 0 / push.l M / cmp.l 768 / bt.d ->T
    case_at = {}
    for k, (o, op, a) in enumerate(ins):
        if o >= switch_at and op == "push.l" and k + 2 < len(ins) and ins[k + 1][1] == "cmp.l" \
                and ins[k + 2][1] == "bt.d" and ins[k - 1][1] == "dup.v":
            case_at[int(ins[k + 2][2].split("->")[1])] = int(a)
        if op == "pushloc.v" and "lvl_now" in a and o > switch_at:
            break
    targets = sorted(case_at)

    def module_at(o):
        cur = None
        for t in targets:
            if t <= o:
                cur = case_at[t]
        return cur

    table = {}
    level = None
    for k, (o, op, a) in enumerate(ins):
        if not (switch_at <= o < loop_end):
            continue
        if op == "pushloc.v" and "lvl_now" in a and ins[k + 1][1].startswith("pushi") and ins[k + 2][1].startswith("cmp"):
            assert ins[k + 2][2] == "768", "a level test that is not ==: %r" % (ins[k + 2],)
            level = int(ins[k + 1][2])
            continue
        if "sk_k" not in a:
            continue
        if op == "pop.i":   # sk_k[i] += c : pushi -5 / push.l i / conv / dup.i 1 / push.v sk_k / push c / add|sub / pop.i
            arith, c, idx = ins[k - 1][1], ins[k - 2], ins[k - 6]
            assert idx[1] == "push.l" and arith.split(".")[0] in ("add", "sub"), ins[k - 7:k + 1]
            v = float(c[2])
            if arith.startswith("sub"):
                v = -v
            table.setdefault(str(module_at(o)), {}).setdefault(str(level), []).append([int(idx[2]), "+=", v])
        elif op == "pop.v":  # sk_k[i] = c : push c / conv / pushi -5 / push.l i / conv / pop.v
            c, idx = ins[k - 5], ins[k - 2]
            assert idx[1] == "push.l" and ins[k - 3] == (ins[k - 3][0], "pushi.e", "-5"), ins[k - 6:k + 1]
            table.setdefault(str(module_at(o)), {}).setdefault(str(level), []).append([int(idx[2]), "=", float(c[2])])

    defaults = {}
    for k, (o, op, a) in enumerate(ins):
        if o >= loop_start:
            break
        if op == "pop.v" and "sk_k" in a and ins[k - 2][1] == "push.l" and ins[k - 3][1:] == ("pushi.e", "-5"):
            c = ins[k - 5] if ins[k - 4][1].startswith("conv") else ins[k - 4]
            try:
                v = float(c[2])
            except ValueError:
                v = c[2]
            defaults.setdefault(int(ins[k - 2][2]), []).append(v)
    used = sorted({row[0] for lv in table.values() for rows in lv.values() for row in rows})
    return table, {str(i): defaults.get(i, []) for i in used}


def main():
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "data")
    table, defaults = extract(parse(open(src, encoding="utf-8")))
    json.dump(table, open(os.path.join(out, "lsf_table.json"), "w"), indent=1)
    json.dump(defaults, open(os.path.join(out, "lsf_defaults.json"), "w"), indent=1)
    print("modules:", sorted(table, key=int), "indices:", sorted(defaults, key=int))


if __name__ == "__main__":
    main()
