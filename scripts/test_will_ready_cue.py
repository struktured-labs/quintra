#!/usr/bin/env python3
"""The MAX-ready burst sits above the hero's head, never on it (#509).

When Will banks a tier, will_bank_charge() spawns the impact burst (OBJ 6)
over the hero. At y - 4 its 8x8 tile covered the top 4 rows of the 16 px
hero and read as a dark hat on Picsean. For each of the five heroes, new
game into the first room, top the Will bar up to the bank threshold, and
check that the burst OAM shows up and ends at or above the hero's top row.
"""
import sys

import test_hero_palette_stage_start as T

IMPACT = 33   # SPR_FX_IMPACT, render/tiles.h
WILL_CHARGE, WILL_LEVEL = 42, 48   # player_t offsets


def cue(cls):
    name = T.HEROES[cls]
    e = T.Emu()
    for _ in range(2400):
        if e.scr() == T.TITLE:
            break
        if e.scr() == T.INTRO:
            e.tick(30)
            e.tap("start")
        e.tick()
    e.tick(30)
    e.tap("start")
    T.check(e.until(lambda: e.scr() == T.CLASS_SELECT, 200), f"{name}: class select")
    e.tick(30)
    for _ in range(cls):
        e.tap("down")
        e.tick(6)
    e.tick(20)
    e.tap("a")
    for f in range(3000):
        e.tick()
        if e.scr() == T.ROOM:
            break
        if e.scr() == T.VIGNETTE and f % 60 == 0:
            e.tap("a")
    e.tick(120)
    T.check(e.scr() == T.ROOM, f"{name}: reached the first room")
    e.m[T.PL + WILL_LEVEL] = 0
    e.m[T.PL + WILL_CHARGE] = 89
    seen = None
    for _ in range(12):
        e.tick()
        oam = [e.oam(i) for i in range(40)]
        bursts = [o for o in oam if o[2] == IMPACT and o[3] & 7 == 6 and o[0]]
        if bursts:
            hero_top = min(o[0] for o in oam[:4])
            seen = (hero_top, min(o[0] for o in bursts))
            break
    T.check(seen is not None, f"{name}: banking Will shows the MAX-ready burst")
    if seen:
        hero_top, burst_top = seen
        T.check(burst_top + 8 <= hero_top,
                f"{name}: burst rows {burst_top}..{burst_top + 7} clear the "
                f"hero's top row {hero_top}")
    e.pb.stop(save=False)


def main():
    for cls in range(5):
        cue(cls)
    if T.FAIL:
        print(f"FAIL: {len(T.FAIL)} check(s)")
        return 1
    print("PASS: the MAX-ready burst clears every hero's head")
    return 0


if __name__ == "__main__":
    sys.exit(main())
