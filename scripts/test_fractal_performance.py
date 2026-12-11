#!/usr/bin/env python3
"""Perf fixture for a fractal Fold Star room (#263, spec slice 5).

docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md section 6:
one N=3 and one N=2 Fold Star plus six crawlers, a 180-frame window that
covers a full bloom. It counts game-loop iterations (_loop_frame_counter) in
180 LCD frames in CGB double speed, like scripts/test_performance.py; 180
means every frame was on time.

The room is the real opening district on a fresh boot, with its own roster
replaced by a planted one so the load does not depend on the seed:

  * Two Fold Stars on camera with stage 9 (Normal) in run_state. The game's
    per-room cap gives the first N=3 and demotes the second to N=2 (section
    3.6 rule 4), which is how a real late room gets this pair.
  * The N=2 star opens 40 updates after the N=3 one (rule 3 asks for at least
    32), so both blooms, holds and retracts fall inside the window.
  * Six crawlers in test_performance.make_fixed_crawlers' mix: three on
    camera (two darts, one viral pulse of 8 radial shots, clocks that fire
    inside the window) and three asleep off camera.
  * The hero has i-frames through the window, so a hit cannot add hit-stop.

The laser (slices 6-7) is not built yet; when it lands, extend the window to
cover one shot and re-measure. The floor is set from the first measurement
(spec: "proposed 165/180, to be set from the first measurement").
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_performance import (  # noqa: E402
    CX, CY, EC, EN, PL, addr, boot_room, loop_frames, put32)

RS = addr("_run_state")
RS_BOSSES, RS_DIFFICULTY = 11, 26
STAGE_9, NORMAL = 8, 0
ENT_ENEMY, FOLD_STAR, SPR_FOLD_STAR = 2, 11, 72
AI = 17                       # ai_data[0]
DEPTH_SET, BLOOMING = 0x80, 0x40
WINDOW = 180
# Measured 175/180 on main 1ac3d01b, after #716 sped up the bloom (it was 168
# before; the same room without the stars: 180). The floor keeps the 3-loop
# margin the fixed-roster fixture has (floor 174, measured 178). Six crawlers
# all on camera measured 149 before #716: #707.
# Since then main itself fell to 172 (d7578ada, after the Fold Star laser
# #728 and per-theme enemy shots #731), and the design fold's per-frame
# flags (Boss Rush card, barks) cost one more loop: 171 (#572).
# #767 recovered it: #731's shape check had made SDCC spill the hostile
# shot's motion and tile-probe temporaries (projectile_update_hostile went
# 4.4% -> 6.4% of these frames). The check is now its own helper and the
# motion is an asm leaf: 176 (main 172). The Fold Star growth sparks
# (#793) then cost 2 loops: main 94aa7bac measures 171, this fix 174, so the
# floor stays 171 and the 3-loop margin is back.
FLOOR = 171
B_DELAY = 40                  # N=2 opens this many updates after N=3


def clear(pb):
    for i in range(32 * 28):
        pb.memory[EN + i] = 0


def plant_star(pb, slot, x, y, clock):
    ep = EN + slot * 28
    pb.memory[ep] = ENT_ENEMY
    pb.memory[ep + 1] = 0x07      # active, alive, on screen
    put32(pb, ep + 2, x << 8)
    put32(pb, ep + 6, y << 8)
    pb.memory[ep + 12] = SPR_FOLD_STAR
    pb.memory[ep + 14] = 18
    pb.memory[ep + 15] = 0        # contracted: clock 1 opens it next update
    pb.memory[ep + AI] = FOLD_STAR
    pb.memory[ep + AI + 1] = clock
    pb.memory[ep + 25] = 0x66
    pb.memory[ep + 26] = 2


def plant_crawler(pb, slot, x, y, ident, clock):
    """Same body as test_performance.make_fixed_crawlers (Blue Crawler)."""
    ep = EN + slot * 28
    pb.memory[ep] = ENT_ENEMY
    pb.memory[ep + 1] = 0x07
    put32(pb, ep + 2, x << 8)
    put32(pb, ep + 6, y << 8)
    pb.memory[ep + 12] = 20
    pb.memory[ep + 13] = 3
    pb.memory[ep + 14] = 8
    pb.memory[ep + 16] = (slot * 3 + 5) & 0x1F or 1
    pb.memory[ep + 20] = clock    # pattern clock
    pb.memory[ep + 21] = ident    # 1 dart, 3 viral pulse
    pb.memory[ep + 25] = 0x77
    pb.memory[ep + 26] = 1


def depth(pb, slot):
    b = pb.memory[EN + slot * 28 + AI + 5]
    return (b >> 1) & 3 if b & DEPTH_SET else None


def main():
    pb = boot_room()
    clear(pb)
    pb.memory[RS + RS_BOSSES] = STAGE_9
    pb.memory[RS + RS_DIFFICULTY] = NORMAL
    cx, cy = pb.memory[CX], pb.memory[CY]
    # The hero waits at the bottom centre; the stars sit in the upper half
    # with room for their arms.
    hx, hy = cx + 72, cy + 112
    pb.memory[PL + 9], pb.memory[PL + 10] = hx & 0xFF, hx >> 8
    pb.memory[PL + 11], pb.memory[PL + 12] = hy & 0xFF, hy >> 8
    pb.memory[PL + 15] = 255      # i-frames for the whole window
    plant_star(pb, 0, cx + 40, cy + 48, clock=1)
    plant_star(pb, 1, cx + 112, cy + 48, clock=1 + B_DELAY)
    on_cam = ((cx + 24, cy + 96, 1, 80), (cx + 128, cy + 96, 1, 50),
              (cx + 56, cy + 88, 3, 80))
    # Off camera as in make_fixed_crawlers: east of the view, else west.
    ox = cx + 216 if cx + 175 < 248 else max(16, cx - 48)
    for i, (x, y, ident, clock) in enumerate(on_cam):
        plant_crawler(pb, 2 + i, x, y, ident, clock)
    for i, y in enumerate((cy + 32, cy + 64, cy + 96)):
        plant_crawler(pb, 5 + i, ox, y, 1, 1)
        pb.memory[EN + (5 + i) * 28 + 1] = 0x03    # active, alive, asleep
    pb.memory[EC] = 8

    seen = {0: 0, 1: 0}           # frames each star spent blooming
    before = loop_frames(pb)
    for _ in range(WINDOW):
        pb.tick()
        for slot in seen:
            if pb.memory[EN + slot * 28 + AI + 5] & BLOOMING:
                seen[slot] += 1
    loops = (loop_frames(pb) - before) & 0xFFFF
    depths = (depth(pb, 0), depth(pb, 1))
    alive = sum(pb.memory[EN + i * 28] == ENT_ENEMY
                and pb.memory[EN + i * 28 + 1] & 1 for i in range(8))
    ended = [not pb.memory[EN + s * 28 + AI + 5] & BLOOMING for s in seen]
    pb.stop(save=False)

    print(f"[fractal-performance] loops={loops}/{WINDOW} depths={depths} "
          f"bloom_frames={seen[0]},{seen[1]} enemies={alive}/8", flush=True)
    assert depths == (3, 2), f"expected one N=3 and one N=2 star, got {depths}"
    assert alive == 8, f"the planted roster thinned: {alive}/8 enemies"
    # A full bloom: the N=3 expanded phase is 144 frames and N=2 is 112.
    assert seen[0] >= 140 and seen[1] >= 100, (
        f"a star did not bloom through the window: {seen}")
    assert all(ended), "a bloom was still out when the window closed"
    assert loops >= FLOOR, (
        f"fractal room missed video rate: {loops}/{WINDOW} loop frames")
    print(f"[fractal-performance] PASS N=3 + N=2 bloom, six crawlers: "
          f"{loops}/{WINDOW} (floor {FLOOR})")


if __name__ == "__main__":
    main()
