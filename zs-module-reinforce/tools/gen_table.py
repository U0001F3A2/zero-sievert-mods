"""Write the bonus table block of mod/init.script from tests/data (the game's own numbers).

For every module, the two highest levels the game codes in lista_skill_factor give the last vanilla
step of each bonus. A reinforcement (an extra level past the vanilla maximum) continues that step
with diminishing returns (see init.script: ml_value). Each row is
    [sk_k index, adds (true: the game does sk_k[i] += d; false: sk_k[i] = v), default,
     value one level below the top, value at the top, kind]
where the values are the stat as the game uses it ("effective"): for an adding row, default + d.
kind: "grow"   additive: top + step * S                (HP, stamina, rolls, damage x, ...)
      "shrink" a multiplier that falls toward 0 (default 1, top < previous): top * (top/prev)^S,
               so it never reaches 0 or goes negative (bleed chance, fatigue, drains, repair cost)
      "flat"   no step to continue (already 0, or the same at both levels)

Usage:  python -I tools/gen_table.py          rewrite the block in mod/init.script
        python -I tools/gen_table.py --check  exit 1 if the block in init.script is not what the data gives
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "tests", "data")
SCRIPT = os.path.join(ROOT, "mod", "init.script")
BEGIN = "-- @@TABLE-BEGIN"
END = "-- @@TABLE-END"
NAMES = ["", "Medical", "Storage", "Bed", "Kitchen", "Recycling", "Gym", "Shooting range", "Forge",
         "Scavenger", "Garden", "Ammo", "Workshop"]
STORAGE = 2


def num(v):
    """A number as Catspeak source: plain decimal digits (no exponent), reading back to the same double."""
    v = float(v)
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    for digits in range(1, 40):
        text = ("%." + str(digits) + "f") % v
        if float(text) == v:
            return text.rstrip("0")
    raise ValueError(v)


def rows_for(levels, defaults):
    top = max(int(k) for k in levels)
    top_rows = levels[str(top)]
    prev_rows = {r[0]: r for r in levels.get(str(top - 1), [])}
    out = []
    for idx, mode, v in top_rows:
        d = float(defaults[str(idx)][0])
        adds = mode == "+="
        top_eff = d + v if adds else v
        if idx in prev_rows:
            pv = prev_rows[idx][2]
            prev_eff = d + pv if adds else pv
        else:
            prev_eff = d
        if top_eff == prev_eff:
            kind = "flat"
        elif d == 1 and top_eff < prev_eff:
            kind = "shrink" if top_eff > 0 else "flat"
        else:
            kind = "grow"
        out.append([idx, adds, d, prev_eff, top_eff, kind])
    return top, out


def table():
    lsf = json.load(open(os.path.join(DATA, "lsf_table.json")))
    defaults = json.load(open(os.path.join(DATA, "lsf_defaults.json")))
    mods = {}
    for m in range(1, 13):
        if m == STORAGE:
            mods[m] = None
            continue
        mods[m] = rows_for(lsf[str(m)], defaults)
    return mods


def block():
    lines = [BEGIN + " (written by tools/gen_table.py from tests/data, the game's lista_skill_factor; do not edit)",
             "ml_table = [",
             "    undefined,"]
    for m, entry in table().items():
        sep = "," if m < 12 else ""
        if entry is None:
            lines.append("    { top: -1, rows: [] }%s    -- %d %s: no bonus; each reinforcement adds a stash page" % (sep, m, NAMES[m]))
            continue
        top, rows = entry
        body = ", ".join("[%d, %s, %s, %s, %s, \"%s\"]" % (i, "true" if a else "false", num(d), num(p), num(t), k)
                         for i, a, d, p, t, k in rows)
        lines.append("    { top: %d, rows: [%s] }%s    -- %d %s" % (top, body, sep, m, NAMES[m]))
    lines.append("]")
    lines.append(END)
    return "\n".join(lines)


def main():
    src = open(SCRIPT, encoding="utf-8", newline="").read()
    crlf = "\r\n" in src
    text = src.replace("\r\n", "\n")
    a = text.index(BEGIN)
    b = text.index(END, a) + len(END)
    new = text[:a] + block() + text[b:]
    if "--check" in sys.argv:
        if new != text:
            print("the table block in mod/init.script differs from tests/data: run tools/gen_table.py")
            sys.exit(1)
        print("table block matches tests/data")
        return
    if crlf:
        new = new.replace("\n", "\r\n")
    open(SCRIPT, "w", encoding="utf-8", newline="").write(new)
    print("wrote the table block")


if __name__ == "__main__":
    main()
