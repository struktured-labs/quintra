#!/usr/bin/env python3
"""Host contract (#707): fold_bloom.c's const bloom_plans[] and change_mask[]
equal what the spec's loops derive from level_ghost / level_len /
level_retract, ROOT_FRAMES and HOLD_FRAMES. Both used to be computed on every
bloom frame; the tables must never drift from them."""

import re
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "src/game/fold_bloom.c").read_text()


def ints(text):
    return [int(v) for v in re.findall(r"-?\d+", text)]


def table(name):
    m = re.search(rf"{name}\[\d*\]\s*=\s*\{{([^}}]*)\}}", SRC)
    assert m, f"{name} not found"
    return ints(m.group(1))


def define(name):
    return int(re.search(rf"#define {name}\s+(\d+)", SRC).group(1))


def derive(n):
    ghost_l, len_l, retr_l = table("level_ghost"), table("level_len"), table("level_retract")
    g, gr, r = [0] * 4, [0] * 4, [0] * 4
    t = define("ROOT_FRAMES")
    for lv in range(1, n + 1):
        g[lv] = t
        t += ghost_l[lv]
        gr[lv] = t
        t += len_l[lv] << 2
    hold = t
    t += define("HOLD_FRAMES")
    for lv in range(n, 0, -1):
        r[lv] = t
        t += retr_l[lv]
    assert t < 256, f"depth {n} plan overflows u8: {t}"
    return g + gr + r + [hold, t]


def derive_mask(n, plan_row):
    g, gr, r = plan_row[0:4], plan_row[4:8], plan_row[8:12]
    len_l, retr_l = table("level_len"), table("level_retract")
    out = []
    for step in range(define("CHANGE_STEPS")):
        t, m = step * 4, 0
        for lv in range(1, n + 1):
            if (t == g[lv] or gr[lv] <= t < gr[lv] + (len_l[lv] << 2)
                    or r[lv] <= t <= r[lv] + retr_l[lv]):
                m |= 1 << lv
        out.append(m)
    return out


def main():
    body = re.search(r"bloom_plans\[4\]\s*=\s*\{(.*?)\n\};", SRC, re.S).group(1)
    rows = [ints(row) for row in re.findall(r"\{\s*\{(.*?)\},\s*$", body, re.M)]
    assert len(rows) == 4, f"expected 4 plan rows, got {len(rows)}"
    assert rows[0] == [0] * 14, f"depth 0 row must be empty: {rows[0]}"
    for n in (1, 2, 3):
        want = derive(n)
        assert rows[n] == want, f"depth {n} plan {rows[n]} != derived {want}"
    steps = define("CHANGE_STEPS")
    assert max(row[-1] for row in rows) <= (steps - 1) * 4, "change_mask too short"
    mbody = re.search(r"change_mask\[4\]\[CHANGE_STEPS\]\s*=\s*\{(.*?)\n\};", SRC, re.S).group(1)
    mrows = [ints(row) for row in re.findall(r"\{([^}]*)\}", mbody)]
    assert len(mrows) == 4 and all(len(m) == steps for m in mrows), "change_mask shape"
    assert mrows[0] == [0] * steps
    for n in (1, 2, 3):
        want = derive_mask(n, rows[n])
        assert mrows[n] == want, f"depth {n} change_mask {mrows[n]} != derived {want}"
    print("[fold-bloom-plan] PASS bloom_plans[] and change_mask[] match the derived phase plan "
          f"(totals {[r[-1] for r in rows[1:]]})")


if __name__ == "__main__":
    main()
