#!/usr/bin/env python3
"""Every Boss Rush header and row sits whole inside its frame (#2008).

Carmelo's Pocket showed the practice intermission as "RACTICE  6 OF": the
header ran from column 2 under the title rule's gem at both ends. The rule
keeps row 0's columns 0-2 and 17-19, so a title has the 14 cells 3-16.

This reads the tilemap on every rush page a run can reach, for every count:
  * the build screen: BOSS  RUSH, and PRACTICE n/10 for n = 2..10;
  * the gift page after fights 1-9, ranked (k OF 10 DOWN) and in practice
    (PRACTICE k/10), with its boss and time, CHOOSE A GIFT between the gems,
    and NEXT and the next boss;
  * Solmar's NEXT ? ? ? page, ranked and in practice;
  * the results, cleared, practice and fallen: the title, and the ladder's
    names (columns 2-13) and splits (14-18) inside its box;
  * the Records page's rush title.
Each title must be found whole in columns 3-16 with the rule's gems still at
columns 2 and 17.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_rush_headers.py
"""
import re
import sys
from pathlib import Path

import quintra_rush_page as page
from test_boss_rush import BOSS, PL, PL_HP, ROOM, TITLE, Emu, kill_boss, sym
from test_title_version import font_tiles

ROOT = Path(__file__).resolve().parent.parent
GEM = 105
UNLOCK = sym("_solmar_session_unlock")
NAMES = re.findall(r'"([A-Z ]+)"', re.search(
    r"rush_boss_name\[RUSH_BOSSES\] = \{(.*?)\};",
    (ROOT / "src/game/boss_rush.c").read_text(), re.S).group(1))
SHORT = NAMES[:9] + ["DRAGMAR"]
fails, seen = [], []


def ok(cond, what):
    if not cond:
        fails.append(what)


def inside(e, y, text, lo, hi, where):
    """`text` whole on row y, between columns lo and hi."""
    want, row = font_tiles(text), e.row(y)
    xs = [x for x in range(21 - len(want)) if row[x:x + len(want)] == want]
    ok(any(lo <= x and x + len(want) - 1 <= hi for x in xs),
       f"{where}: '{text}' is not whole in columns {lo}-{hi} of row {y}: {row}")


def title(e, text, where, framed=True):
    row = e.row(0)
    if framed:
        ok(row[2] == GEM and row[17] == GEM, f"{where}: the title rule's gems moved: {row}")
    inside(e, 0, text, 3, 16, where)
    seen.append(text)


def to_build(unlocked):
    e = Emu()
    assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
    e.m[UNLOCK] = 1 if unlocked else 0
    e.tick(20)
    e.tap("b")
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(25)
    return e


def fight(e):
    assert e.until(lambda: e.scr() == ROOM, 900) >= 0, "no arena"
    e.tick(30)
    kill_boss(e)
    assert e.until(lambda: e.scr() == BOSS, 700) >= 0, "no page after the kill"
    e.tick(30)


def gift_page(e, k, first):
    where = f"gift page after fight {k}{' (practice)' if first else ''}"
    title(e, f"PRACTICE {k}/10" if first else f"{k} OF 10 DOWN", where)
    inside(e, 1, NAMES[k - 1], 1, 12, where)
    ok(e.row(1)[18] != font_tiles(" ")[0], f"{where}: no time at the row's end: {e.row(1)}")
    inside(e, 2, "CHOOSE A GIFT", 2, 16, where)
    inside(e, 17, "NEXT", 0, 19, where)
    inside(e, 17, NAMES[k], 7, 19, where)
    e.tap("a")


def ladder(e, first, k, failed, where):
    for i in range(10):
        inside(e, 2 + i, SHORT[i], 2, 13, where)
        mark = "SKIP" if i < first else "DIED" if (failed and i == k) else None
        if mark:
            inside(e, 2 + i, mark, 14, 18, where)
        elif i < k:                                  # m:ss from column 14
            inside(e, 2 + i, ":", 15, 16, where)


def ranked():
    e = to_build(True)
    title(e, "BOSS  RUSH", "build screen")
    e.tap("a")
    for k in range(1, 10):
        fight(e)
        gift_page(e, k, 0)
    fight(e)                                         # Hexa: his page
    title(e, "RUSH CLEARED", "NEXT ? ? ? page", framed=False)   # a bare page
    inside(e, 7, "NEXT  ? ? ?", 0, 19, "NEXT ? ? ? page")
    e.tap("b")
    e.tick(40)
    title(e, "RUSH CLEARED", "results, cleared")
    ladder(e, 0, 10, False, "results, cleared")
    e.tap("start")
    assert e.until(lambda: e.scr() == TITLE, 400) >= 0
    e.tick(40)
    e.tap("select")
    e.tick(60)
    e.tap("right")
    e.tick(30)
    title(e, "BOSS RUSH", "Records, rush page")
    e.pb.stop(save=False)


def practice():
    e = to_build(True)
    page.to_row(e.pb, page.OPT_BOSS)
    for n in range(2, 11):                           # first fight 1..9
        page.tap(e.pb, "right")
        title(e, f"PRACTICE {n:>2}/10", f"build screen, first fight {n}")
    page.tap(e.pb, "right")                          # wraps to Harkstone (ranked)
    page.tap(e.pb, "right")                          # Briar: practice from 2
    e.tap("a")
    for k in range(2, 10):
        fight(e)
        gift_page(e, k, 1)
    fight(e)
    title(e, "PRACTICE", "NEXT ? ? ? page, practice", framed=False)
    e.tap("b")
    e.tick(40)
    title(e, "PRACTICE", "results, practice")
    ladder(e, 1, 10, False, "results, practice")
    e.pb.stop(save=False)


def fallen():
    e = to_build(False)
    e.tap("a")
    assert e.until(lambda: e.scr() == ROOM, 900) >= 0
    e.tick(30)
    e.m[PL + PL_HP] = 0
    assert e.until(lambda: e.scr() == BOSS, 900) >= 0
    e.tick(40)
    title(e, "RUSH  FALLEN", "results, fallen")
    ladder(e, 0, 0, True, "results, fallen")
    e.pb.stop(save=False)


def main():
    ranked()
    practice()
    fallen()
    for f in fails:
        print("  FAIL", f)
    print(f"[rush-headers] {'FAIL' if fails else 'PASS'} {len(seen)} titles read")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
