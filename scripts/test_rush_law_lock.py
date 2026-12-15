#!/usr/bin/env python3
"""Boss Rush never solves a Law Lock maze, so a gift never shows a second of black (#1353).

A rush arena has no dungeon maze, but law_lock_active() used to treat it as a
Law Lock stage: room entry painted gates through law_lock_apply_room ->
law_lock_ensure, and each fight's new bosses_beaten missed the cache, so the
maze solve (ll_generate, ~25 frames) reran behind the black entry veil before
every Law Lock stage's arena. After a gift that held the screen black 60-65
frames (stages 4, 6, 7, 8 and 9).

Runs the whole rush (fights 1-9 and the Hexa finale) with the kills simulated as
test_boss_rush.py does, and checks:
  - ll_generate never runs (a hook on the ROM's own entry point);
  - no arena carries a Law Lock gate or altar;
  - every gift -> arena hand-off keeps the black veil under VEIL_MAX frames.

  uv run --with pyboy python scripts/test_rush_law_lock.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402

VEIL = tb.sym("_palette_veil")
GATE_DIRS = tb.sym("_law_lock_gate_dirs")
HAS_ALTAR = tb.sym("_law_lock_has_altar")
LL_GEN = tb.sym("_ll_generate")
# A backstop: the ll_generate hook is the exact check. Fixed, the worst
# hand-off reads 42-43 frames (gift 8 -> the Unnamer, and it grows with
# stage art); main's solves gave 50 39 45 49 46 56 60 69 19, four of them
# at or over this cap.
VEIL_MAX = 50


def main():
    e = tb.Emu()
    solves = []
    e.pb.hook_register(LL_GEN >> 16, LL_GEN & 0xFFFF,
                       lambda _: solves.append(e.m[tb.RS + tb.RS_BB]), None)
    if tb.start_rush(e) is False:
        tb.check(False, "title B -> loadout reveal")
        sys.exit(1)
    worst = 0
    for k in range(9):
        n = e.until(lambda: e.scr() == tb.ROOM and e.m[tb.IS_BOSS] == 1
                    and e.m[VEIL] == 0, 900)
        tb.check(n >= 0, f"fight {k + 1}: arena shown")
        tb.check(e.m[GATE_DIRS] == 0 and e.m[HAS_ALTAR] == 0,
                 f"fight {k + 1}: no Law Lock gate ({e.m[GATE_DIRS]:#x}) "
                 f"or altar ({e.m[HAS_ALTAR]})")
        e.tick(30)
        tb.kill_boss(e)
        tb.check(e.until(lambda: e.scr() == tb.BOSS, 400) >= 0,
                 f"fight {k + 1}: post-kill beat -> gift page")
        e.tick(10)
        e.tap("a")
        black = 0
        for _ in range(400):
            if e.scr() == tb.ROOM and e.m[tb.IS_BOSS] == 1 and e.m[VEIL] == 0:
                break
            if e.scr() == tb.ROOM and e.m[VEIL]:
                black += 1
            e.tick()
        worst = max(worst, black)
        print(f"     gift {k + 1} -> fight {k + 2}: {black} veiled frames")
        tb.check(black < VEIL_MAX,
                 f"gift {k + 1}: veil held {black} frames (< {VEIL_MAX})")
    tb.check(not solves, f"no Law Lock maze solve in the rush (solves at "
             f"bosses_beaten {solves})")
    e.pb.stop(save=False)
    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    print(f"\nrush law lock: all checks passed (worst veil {worst} frames)")


if __name__ == "__main__":
    main()
