#!/usr/bin/env python3
"""No boss name on the Boss Rush results touches its result (#1912).

"HEXA DRAGMARDIED": the ladder gives a name the 12 cells from column 2 and its
result the cells from 14, so a 12-letter name ran into it. Every row is read
from the screen with every result it can have (DIED, SKIP, --, and times from
seconds to longer than any fight), after a death in the first arena with the
run's own numbers set. A name must be whole, with an empty cell before the
result, and the result inside the frame. test_records_page.py checks the Boss
Rush records page the same way.

  uv run --with pyboy python scripts/test_rush_results_names.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import BOSS, IS_BOSS, PL, PL_HP, ROOM, ROOT, Emu, check, start_rush  # noqa: E402
from test_rush_practice import FOES  # noqa: E402
from test_title_version import font_tiles  # noqa: E402

# rush_sav_t (boss_rush.c), in cart RAM bank 3.
R_K, R_SPLIT, R_FIRST = 0xA001, 0xA00B, 0xA027
NAMES = FOES[:9] + ["DRAGMAR"]
FRAME = 103
#        fights won, first arena, seconds a fight
CASES = [(k, 0, 65) for k in range(10)] + [(10, 0, t) for t in (5, 599, 600, 5999, 6000, 65535)] \
    + [(9, 9, 65), (6, 5, 65)]


def results(e, start, won, first, t):
    e.pb.load_state(io.BytesIO(start))
    e.m[3, R_K], e.m[3, R_FIRST] = won, first
    for k in range(10):
        e.m[3, R_SPLIT + 2 * k], e.m[3, R_SPLIT + 2 * k + 1] = t & 255, t >> 8
    e.m[PL + PL_HP] = 0
    assert e.until(lambda: e.scr() == BOSS, 900) >= 0, "a death did not reach the results"
    e.tick(40)
    shown = min(t, 5999)
    clock = f"{shown // 60}:{shown % 60:02}"
    bad = []
    for k in range(10):
        word = "SKIP" if k < first else clock if k < won else "DIED" if k == won else "--"
        row = e.row(2 + k)
        name = font_tiles(NAMES[k].ljust(11))
        if row[2:19] != name + font_tiles(" " + word.ljust(5)) or row[19] != FRAME:
            bad.append((NAMES[k], word, row))
    check(not bad, f"{won} won, from {first + 1}, {clock} each: every name clear of its result {bad[:2]}")


def main():
    e = Emu()
    assert start_rush(e) is not False
    assert e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) >= 0
    e.tick(60)
    out = io.BytesIO()
    e.pb.save_state(out)
    for case in CASES:
        results(e, out.getvalue(), *case)
        if case[0] == 9 and not case[1]:
            (ROOT / "tmp").mkdir(exist_ok=True)
            e.pb.screen.image.convert("RGB").save(ROOT / "tmp/rush-results-names.png")
    e.pb.stop(save=False)
    assert not tb.FAIL, f"{len(tb.FAIL)} failures"
    print("PASS: ten names, every result, a cell between them")


if __name__ == "__main__":
    main()
