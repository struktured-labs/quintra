#!/usr/bin/env python3
"""#1255: the Void Lord never blinks into view undrawn and unhittable.

Room 220 is 224 px wide (camera x 0..64). EF_ON_SCREEN was refreshed only
when the camera entered a new 16 px sector, and it tested the anchor point.
With the hero on the right (camera 64) and the core on anchor 0 (40,32), the
refresh cleared the flag although the body is in view. The core's next blink
to (104,32), in full view, kept that stale flag until the camera next
changed sector, so it was not drawn, its contact was skipped and shots
passed through it, while World Collapse kept charging.

Now a Colossus is judged by its body (x-8..x+40), and every boss blink
recomputes the flag on the tick of the jump.

Live ROM, stage 9 Colossus arena (test_boss_identity.enter_boss(8)):
  1. sector arm: the hero walks right until the camera reaches 64 while the
     core holds anchor 0; the flag stays set there (its body spans 32..80).
  2. blink arm: the core blinks to (104,32); on every frame after it the
     flag is set and the core draws its 16 cells. FIXTURE: it really jumped.
  3. stale arm: the flag is cleared by hand just before a blink (a flag left
     stale by anything); the blink tick sets it again. FIXTURE: the camera
     stays in one sector, so no sector refresh can be what set it.
  4. hit arm: where the stale arm's blink left it, (160,64), the hero fires
     up at the core from below (the camera held at 64); its HP drops.

On main 131d2144 arms 1-4 fail (flags 0x0B, 1 sprite near the core).

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_void_lord_blink_visible.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import PL, enter_boss, put16  # noqa: E402
from test_colossal_void import CAMERA_X, clear_disposable, position  # noqa: E402

EF_ON_SCREEN = 0x04
STATE, TIMER, HP = 15, 16, 14
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def core_sprites(pb, core_x, core_y):
    """Hardware OAM cells inside the core's 32x32 box (with an 8 px rim)."""
    m, cam = pb.memory, pb.memory[CAMERA_X]
    sx, sy = core_x - cam, core_y
    n = 0
    for i in range(40):
        y, x = m[0xFE00 + 4 * i] - 16, m[0xFE00 + 4 * i + 1] - 8
        if -16 < y < 144 and sx - 8 <= x < sx + 40 and sy - 8 <= y < sy + 40:
            n += 1
    return n


def hold_anchor(pb, boss, x, y, state):
    m = pb.memory
    m[boss + STATE] = state
    m[boss + TIMER] = 0
    put16(pb, boss + 3, x)
    put16(pb, boss + 7, y)


def main() -> int:
    pb, boss = enter_boss(8, keep_open=True)
    m = pb.memory
    try:
        clear_disposable(pb)
        m[PL + 15] = 255                    # i-frames: the hero survives
        hold_anchor(pb, boss, 40, 32, 0)
        put16(pb, PL + 9, 200)
        put16(pb, PL + 11, 100)
        flags = []
        for _ in range(120):
            m[boss + TIMER] = 0             # hold anchor 0
            m[PL + 15] = 255
            pb.tick()
            if m[CAMERA_X] == 64:
                flags.append(m[boss + 1])
        check(len(flags) > 20, f"fixture: the camera reaches 64 with the core on (40,32) ({len(flags)} frames)")
        check(flags and all(f & EF_ON_SCREEN for f in flags),
              f"[sector] the core on anchor 0 stays on screen at camera 64 (flags {sorted(set(map(hex, flags)))})")

        print("[blink] the core blinks to (104,32)")
        m[boss + TIMER] = 35
        seen = []
        for _ in range(12):
            pb.tick()
            m[PL + 15] = 255
            seen.append((position(pb, boss), m[boss + 1], core_sprites(pb, 104, 32)))
        check(seen[0][0] == (104, 32), f"fixture: the core jumped to (104,32) ({seen[0][0]})")
        check(all(f & EF_ON_SCREEN for _, f, _ in seen),
              f"the flag is set on every frame after the blink ({[hex(f) for _, f, _ in seen]})")
        drawn = sum(1 for _, _, n in seen if n >= 16)
        check(drawn >= 8, f"the core draws its 16 cells after the blink ({drawn}/12 frames; {[n for _, _, n in seen]})")

        print("[stale] a stale flag is recomputed on the blink tick")
        cam0 = m[CAMERA_X]
        m[boss + 1] &= ~EF_ON_SCREEN & 0xFF
        m[boss + TIMER] = 35
        before = position(pb, boss)
        after_flag, jumped_at = None, None
        for f in range(4):
            pb.tick()
            m[PL + 15] = 255
            if position(pb, boss) != before:
                # A frame can end in the pass of the blink, between its jump
                # and its flag: read it once that pass is over.
                if not m[boss + 1] & EF_ON_SCREEN:
                    pb.tick()
                after_flag, jumped_at = m[boss + 1], f
                break
        check(jumped_at is not None and m[CAMERA_X] == cam0,
              f"fixture: the core jumped {before} -> {position(pb, boss)} with the camera still at {cam0}")
        check(after_flag is not None and bool(after_flag & EF_ON_SCREEN),
              f"the blink tick set the flag again ({hex(after_flag or 0)})")

        print("[hit] where that blink left it, (160,64), a shot from below hits it")
        check(position(pb, boss) == (160, 64) and m[CAMERA_X] == 64,
              f"fixture: the core is at {position(pb, boss)}, camera {m[CAMERA_X]}")
        hp0, hit, cams = m[boss + HP], False, set()
        for f in range(90):
            m[boss + TIMER] = 0
            m[PL + 15] = 255
            put16(pb, PL + 9, 168)          # under the core: camera stays 64
            put16(pb, PL + 11, 112)
            if f % 6 == 0:
                pb.button("up")
            if f % 6 == 2:
                pb.button("a")
            pb.tick()
            cams.add(m[CAMERA_X])
            if m[boss + HP] < hp0:
                hit = True
                break
        check(cams == {64}, f"fixture: the camera held 64 while firing ({sorted(cams)})")
        check(hit, f"the core takes damage (hp {hp0} -> {m[boss + HP]}, "
                   f"flags {hex(m[boss + 1])})")
    finally:
        pb.stop(save=False)
    if FAIL:
        print(f"[void-lord-blink] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[void-lord-blink] PASS the Void Lord blinks into view drawn and hittable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
