#!/usr/bin/env python3
"""#840: Boss Rush gives each hero a share of the rush Colossus HP.

rush_colossus_hp (boss_rush.c) scales fights 0-8 by rush_hero_hp_pct
[class_id] on top of the per-fight share; the campaign never calls it. A
fight's base HP depends only on its stage (procgen.c), so the first arena's
giant must hold Wolfkin's HP scaled by each hero's percent from the table.

  PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \\
      python scripts/test_rush_hero_hp.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402

SRC = (tb.ROOT / "src/game/boss_rush.c").read_text()
PCT = [int(v) for v in re.search(
    r"rush_hero_hp_pct\[5\]\s*=\s*\{([^}]*)\}", SRC).group(1).split(",")]
CURSOR = tb.sym("_class_select_cursor")
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def first_arena_hp(cls):
    """Pick `cls` on the reveal page's class select; the fight-0 giant's HP."""
    e = tb.Emu()
    try:
        if e.until(lambda: e.scr() == tb.TITLE, 3000) < 0:
            return None
        e.tick(20)
        e.tap("b")
        e.until(lambda: e.scr() == tb.BOSS, 600)
        e.tick(20)
        e.tap("select")
        if e.until(lambda: e.scr() == 2, 300) < 0:
            return None
        e.tick(20)
        for _ in range(10):
            if e.m[CURSOR] == cls:
                break
            e.tap("down")
        if e.m[CURSOR] != cls:
            return None
        e.tap("a")
        e.until(lambda: e.scr() == tb.BOSS, 600)
        e.tick(20)
        e.tap("a")
        if e.until(lambda: e.scr() == tb.ROOM and e.m[tb.IS_BOSS] == 1, 900) < 0:
            return None
        e.tick(30)
        if e.m[tb.PL] != cls:
            return None
        g = e.giant()
        return g[1] if g and g[0] == 0 else None
    finally:
        e.pb.stop(save=False)


def main():
    fail = []
    hp = [first_arena_hp(c) for c in range(5)]
    print("fight 0 giant HP by hero:", dict(zip(HEROES, hp)), "pct", PCT)
    if None in hp:
        fail.append(f"could not reach every hero's first arena: {hp}")
    elif PCT[0] != 100:
        fail.append(f"Wolfkin's share is the reference and must be 100 (is {PCT[0]})")
    else:
        for c in range(5):
            want = max(1, hp[0] * PCT[c] // 100)
            ok = hp[c] == want
            print(f"{'ok  ' if ok else 'FAIL'} {HEROES[c]}: {hp[c]} == {hp[0]} * {PCT[c]}% = {want}")
            if not ok:
                fail.append(HEROES[c])
    if fail:
        print("FAILED:", fail)
        sys.exit(1)
    print("rush hero HP: all checks passed")


if __name__ == "__main__":
    main()
