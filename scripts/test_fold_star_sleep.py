#!/usr/bin/env python3
"""A Fold Star that falls asleep mid-bloom leaves no tendril painted (#1093).

lane4 saw it on seed 0xDEC13001, Ember room 49 (248x248), frame ~4,000:
four Fold Stars asleep off camera, one in state 1 with FOLD_BLOOMING still
set and a diagonal arm of hot cells painted beside the hero, inert (nothing
ticks a sleeping star, so nothing hurt and nothing repainted) until it woke.

This plants the same situation in a wide room without the pilot run:

  * a depth-3 (stage 9, Normal) star blooms on camera, and is let run to
    its hold, every level out;
  * the hero walks to the far corner, the camera follows into another
    sector, and the refresh puts the star to sleep (EF_ON_SCREEN clear);
  * then the star's FOLD_BLOOMING is clear and every cell its bloom painted
    shows the tile it had before the bloom;
  * the hero walks back, the star wakes, blooms again, and that bloom still
    ends with every cell restored.

Before the fix the asleep star kept FOLD_BLOOMING and its cells stayed
painted.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_performance import (  # noqa: E402
    CX, CY, EC, EN, PL, addr, boot_room, put32)

RS = addr("_run_state")
BG_ORIGIN_X = addr("_room_bg_origin_x")
BG_ORIGIN_Y = addr("_room_bg_origin_y")
RS_BOSSES, RS_DIFFICULTY = 11, 26
STAGE_9, NORMAL = 8, 0
ENT_ENEMY, FOLD_STAR, SPR_FOLD_STAR = 2, 11, 72
AI = 17                       # ai_data[0]
EF_ON_SCREEN = 0x04
BLOOMING = 0x40
TENDRIL = range(55, 64)       # BGT_COLOSSUS_VOID (ghost) and the hot veins
STAR = (40, 48)               # top-left of the 248x248 field
NEAR, FAR = (72, 60), (216, 216)

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def bg_tile(pb, tx, ty):
    mx = (pb.memory[BG_ORIGIN_X] + tx) & 31
    my = (pb.memory[BG_ORIGIN_Y] + ty) & 31
    vbk = pb.memory[0xFF4F]   # read tiles, not attributes (#572)
    pb.memory[0xFF4F] = 0
    tile = pb.memory[0x9800 + my * 32 + mx]
    pb.memory[0xFF4F] = vbk
    return tile


def put_hero(pb, x, y):
    pb.memory[PL + 9], pb.memory[PL + 10] = x & 0xFF, x >> 8
    pb.memory[PL + 11], pb.memory[PL + 12] = y & 0xFF, y >> 8


def star(pb):
    ep = EN
    return pb.memory[ep + 1], pb.memory[ep + 15], pb.memory[ep + AI + 5]


def around(cx, cy):
    return [(cx + dx, cy + dy) for dx in range(-6, 7) for dy in range(-6, 7)
            if 0 < cx + dx < 30 and 0 < cy + dy < 30]


def walk_until(pb, x, y, want_on_screen, limit=240):
    """Teleport the hero; the camera follows. Tick until the star's
    EF_ON_SCREEN is what we want."""
    put_hero(pb, x, y)
    for n in range(limit):
        pb.memory[PL + 15] = 255
        pb.tick()
        if bool(pb.memory[EN + 1] & EF_ON_SCREEN) == want_on_screen:
            return n
    return None


def main():
    pb = boot_room()
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.memory[RS + RS_BOSSES] = STAGE_9
    pb.memory[RS + RS_DIFFICULTY] = NORMAL
    put_hero(pb, *NEAR)
    for _ in range(60):
        pb.memory[PL + 15] = 255
        pb.tick()
    check(pb.memory[CX] < 24 and pb.memory[CY] < 24,
          f"camera settles top-left ({pb.memory[CX]},{pb.memory[CY]})")

    # Room tiles around the star before it ever blooms.
    cx, cy = (STAR[0] + 4) >> 3, (STAR[1] + 4) >> 3
    cells = around(cx, cy)
    base = {c: bg_tile(pb, *c) for c in cells}

    ep = EN
    pb.memory[ep] = ENT_ENEMY
    pb.memory[ep + 1] = 0x07          # active, alive, on screen
    put32(pb, ep + 2, STAR[0] << 8)
    put32(pb, ep + 6, STAR[1] << 8)
    pb.memory[ep + 12] = SPR_FOLD_STAR
    pb.memory[ep + 14] = 18
    pb.memory[ep + 15] = 0            # contracted: clock 1 opens it next update
    pb.memory[ep + AI] = FOLD_STAR
    pb.memory[ep + AI + 1] = 1
    pb.memory[ep + 25] = 0x66
    pb.memory[ep + 26] = 2
    pb.memory[EC] = 1

    # Run into the hold (depth 3: hold at u = 92..115 of 144).
    started = None
    for f in range(200):
        pb.memory[PL + 15] = 255
        pb.tick()
        if star(pb)[2] & BLOOMING:
            started = f
            break
    check(started is not None, "the planted depth-3 star blooms on camera")
    if started is None:
        pb.stop(save=False)
        return 1
    for _ in range(100):
        pb.memory[PL + 15] = 255
        pb.tick()
    painted = {c for c in cells if bg_tile(pb, *c) in TENDRIL and base[c] not in TENDRIL}
    check(len(painted) >= 12 and star(pb)[2] & BLOOMING,
          f"mid-bloom: {len(painted)} tendril cells painted, still blooming")

    # Walk away: the camera leaves the star's sector and it falls asleep.
    n = walk_until(pb, *FAR, want_on_screen=False)
    check(n is not None, f"the star falls asleep off camera (after {n} frames)")
    for _ in range(8):
        pb.memory[PL + 15] = 255
        pb.tick()
    flags, state, ai5 = star(pb)
    left = sorted(c for c in painted if bg_tile(pb, *c) != base[c])
    check(not (flags & EF_ON_SCREEN), "the star is still asleep")
    check(not (ai5 & BLOOMING), f"asleep, the star no longer blooms (ai5 {ai5:#04x})")
    check(not left, f"asleep, every bloom cell shows its room tile again "
                    f"({len(left)} still painted: {left[:6]})")

    # Walk back: it wakes, blooms again, and that bloom ends clean.
    n = walk_until(pb, *NEAR, want_on_screen=True)
    check(n is not None, f"the star wakes when the camera returns (after {n} frames)")
    bloomed = ended = False
    for _ in range(900):
        pb.memory[PL + 15] = 255
        pb.tick()
        b = bool(star(pb)[2] & BLOOMING)
        bloomed = bloomed or b
        if bloomed and not b:
            ended = True
            break
    check(bloomed and ended, f"awake again, it blooms and ends a bloom "
                             f"(bloomed {bloomed}, ended {ended})")
    for _ in range(8):
        pb.tick()
    # The core may have hunted the hero since; check cells round where it is.
    sx = (pb.memory[EN + 3] | (pb.memory[EN + 4] << 8)) + 4 >> 3
    sy = (pb.memory[EN + 7] | (pb.memory[EN + 8] << 8)) + 4 >> 3
    stray = [c for c in around(sx, sy) + cells if bg_tile(pb, *c) in TENDRIL
             and base.get(c, 0) not in TENDRIL]
    check(not stray, f"after that bloom no tendril cell is left ({stray[:6]})")
    pb.stop(save=False)

    if failures:
        print(f"[fold-star-sleep] FAIL {len(failures)}")
        return 1
    print("[fold-star-sleep] PASS a sleeping Fold Star leaves no bloom painted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
