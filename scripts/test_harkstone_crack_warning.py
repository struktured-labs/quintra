#!/usr/bin/env python3
"""Harkstone's landing can be walked out of on sight (#1823).

The floor cracks where the stone lands next. It cracked for 36 ticks: an
average player reacts after 21, and 15 more did not clear a 48 px stone. The
landing took 40% of all the health lost in the stage-1 arena, and 88% of the
heroes it hit were less than 16 px from the edge.

Live ROM, Normal and Easy, Sauran (as slow as any hero walks), every well:

  * the hero stands anywhere in the landing spot, sees the cracks, does
    nothing for 21 frames, then walks out the nearest way: never hurt;
  * control: a hero who stays is hurt, on every well;
  * the cracks frame the whole spot, its top row and its bottom row, and the
    landing takes them away.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_crack_warning.py
"""
import sys

from balance_arena import PROFILES
from test_boss_identity import PL, addr, enter_boss, put16
from quintra_harkstone import _header_int, guard_next
from test_harkstone import BODY_MAP, HK, WELLS, bg, clear_hostile_shots

REACT = PROFILES["average"]["reaction"]
CRACK = 19                      # BGT_FLOOR2, the socket's cracked tile
SIDE = HK * 8
ROOM_X, ROOM_Y = (8, 200), (8, 112)     # where a hero can stand in the arena
HP, IFRAMES = PL + 2, PL + 15
WELL = addr("_hk_well")


def cracked(pb, w, row):
    tx, ty = WELLS[w]
    shape = BODY_MAP[(HK - 1) * HK:]
    return all(bg(pb, 0, tx + c, ty + row) == CRACK for c in range(HK) if shape[c])


def way_out(w, x, y):
    """The shortest walk off the landing spot: (button, px)."""
    bx, by = WELLS[w][0] * 8, WELLS[w][1] * 8
    ways = [("left", x - (bx - 14), bx - 14 >= ROOM_X[0]),
            ("right", bx + SIDE - 1 - x, bx + SIDE - 1 <= ROOM_X[1]),
            ("up", y - (by - 16), by - 16 >= ROOM_Y[0]),
            ("down", by + SIDE - 7 - y, by + SIDE - 7 <= ROOM_Y[1])]
    return min(((px, b) for b, px, ok in ways if ok))[::-1]


def one(pb, boss, well, at, walk):
    """One landing on `well` with the hero at `at` in it: (HP lost, walk px)."""
    hero = (WELLS[well][0] * 8 + at[0], WELLS[well][1] * 8 + at[1])
    for _ in range(900):                # round to the well before it
        pb.memory[IFRAMES], pb.memory[HP] = 255, 8
        clear_hostile_shots(pb)
        guard_next(pb)
        pb.tick()
        if pb.memory[WELL] == (well + 2) % 3 and pb.memory[boss + 10] > 70:
            break
    else:
        raise AssertionError(f"well {well} never came up")
    seen, low = None, 8
    button, px = way_out(well, *hero)
    axis, sign = (PL + 9 if button in ("left", "right") else PL + 11,
                  -1 if button in ("left", "up") else 1)
    begun = hero[0] if axis == PL + 9 else hero[1]

    def stop_outside():
        # 4 px clear is out: walking on, the next stone along gets in the way.
        if (pb.memory[axis] - begun) * sign >= px + 4:
            pb.button_release(button)
    for f in range(200):
        clear_hostile_shots(pb)
        guard_next(pb)
        if seen is None:
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
            pb.memory[HP] = 8
            if cracked(pb, well, HK - 1):
                assert cracked(pb, well, 0), f"well {well}: the top edge is not marked"
                seen = f
        pb.memory[IFRAMES] = 0
        if walk and seen is not None and f == seen + REACT:
            pb.button_press(button)
        pb.tick()
        stop_outside()
        low = min(low, pb.memory[HP])
        if pb.memory[WELL] == well:
            break
    assert seen is not None, f"well {well}: no cracks before the landing"
    for _ in range(12):
        clear_hostile_shots(pb)
        pb.tick()
        stop_outside()
        low = min(low, pb.memory[HP])
    pb.button_release(button)
    for _ in range(4):
        pb.tick()
    lost = 8 - low
    assert not cracked(pb, well, 0) and not cracked(pb, well, HK - 1), "cracks left under the stone"
    return lost, px


def main():
    fails = []
    spots = [(x, y) for x in (0, 9, 17, 26, 35) for y in (0, 10, 16, 22, 32)]
    for easy in (False, True):
        pb, boss = enter_boss(0, keep_open=True, authored_hp=220, easy=easy, hero=1)
        worst = 0
        for well in range(3):
            lost, _ = one(pb, boss, well, (17, 16), walk=False)
            if not lost:
                fails.append(f"control: well {well} spares a hero who stays")
            for at in spots:
                x, y = WELLS[well][0] * 8 + at[0], WELLS[well][1] * 8 + at[1]
                if not (ROOM_X[0] <= x <= ROOM_X[1] and ROOM_Y[0] <= y <= ROOM_Y[1]):
                    continue
                lost, px = one(pb, boss, well, at, walk=True)
                worst = max(worst, px)
                if lost:
                    fails.append(f"{'Easy' if easy else 'Normal'} well {well} at {at}, "
                                 f"{px} px to go: lost {lost}")
        pb.stop(save=False)
        print(f"[crack-warning] {'Easy' if easy else 'Normal'}: longest walk out {worst} px, "
              f"{_header_int('HK_CRACK_TICKS')} ticks of cracks, {REACT} to react")
    for f in fails[:12]:
        print("[crack-warning] FAIL", f)
    print(f"[crack-warning] {'FAIL %d' % len(fails) if fails else 'PASS every spot can be left on sight'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
