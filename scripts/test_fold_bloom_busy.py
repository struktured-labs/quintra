#!/usr/bin/env python3
"""Live-ROM contract for the Fold Star busy-room valve (#707).

A fractal bloom on top of six awake, on-camera crawlers dropped the opening
district to 149/180 loop frames. fold_bloom.c now skips the bloom for a beat
(the star uses its plain echo, N unchanged) while FOLD_BLOOM_BUSY (6) or more
enemies other than Fold Stars are awake on camera.

Same planted room as scripts/test_performance.py and #263's perf fixture:
the real opening district on a fresh boot, roster replaced, stage 9 Normal,
one N=3 and one N=2 Fold Star, hero on i-frames.

  * Six crawlers on camera: neither star blooms in the 180-frame window,
    both still hold their depth, and the loop keeps >= BUSY_FLOOR frames.
  * Three on camera and three asleep off camera (the fixed-roster mix):
    both stars still bloom, so the valve does not touch ordinary rooms.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_performance import (  # noqa: E402
    CX, CY, EC, EN, PL, addr, boot_room, loop_frames, put32)

ROOT = Path(__file__).resolve().parent.parent
RS = addr("_run_state")
RS_BOSSES, RS_DIFFICULTY = 11, 26
STAGE_9, NORMAL = 8, 0
ENT_ENEMY, FOLD_STAR, SPR_FOLD_STAR = 2, 11, 72
AI = 17                       # ai_data[0]
DEPTH_SET, BLOOMING = 0x80, 0x40
WINDOW = 180
B_DELAY = 40
# Measured on main 67a4ab37 + #707: 179/180 with the valve (149 before it;
# the same room with no stars is also 179). The three-crawler room blooms
# both stars at 175-176 (about 170 before #707's bloom hot-path work); its
# floor also pins that work.
BUSY_FLOOR = 175
# 170 since #760's STAT interrupt (its HBlank wait each frame; see
# test_fractal_performance.py FLOOR): 171 on main f7b59b10 without it.
BLOOM_FLOOR = 170


def busy_threshold():
    hdr = (ROOT / "src/game/fold_bloom.h").read_text()
    return int(re.search(r"#define FOLD_BLOOM_BUSY (\d+)", hdr).group(1))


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


def plant_crawler(pb, slot, x, y, ident, clock, awake=True):
    """Same body as test_performance.make_fixed_crawlers (Blue Crawler)."""
    ep = EN + slot * 28
    pb.memory[ep] = ENT_ENEMY
    pb.memory[ep + 1] = 0x07 if awake else 0x03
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


def run(on_camera):
    pb = boot_room()
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.memory[RS + RS_BOSSES] = STAGE_9
    pb.memory[RS + RS_DIFFICULTY] = NORMAL
    cx, cy = pb.memory[CX], pb.memory[CY]
    hx, hy = cx + 72, cy + 112
    pb.memory[PL + 9], pb.memory[PL + 10] = hx & 0xFF, hx >> 8
    pb.memory[PL + 11], pb.memory[PL + 12] = hy & 0xFF, hy >> 8
    pb.memory[PL + 15] = 255      # i-frames for the whole window
    plant_star(pb, 0, cx + 40, cy + 48, clock=1)
    plant_star(pb, 1, cx + 112, cy + 48, clock=1 + B_DELAY)
    cams = [(cx + 24, cy + 96, 1, 80), (cx + 128, cy + 96, 1, 50),
            (cx + 56, cy + 88, 3, 80), (cx + 144, cy + 72, 1, 20),
            (cx + 8, cy + 72, 3, 40), (cx + 96, cy + 104, 1, 60)]
    for i, (x, y, ident, clock) in enumerate(cams[:on_camera]):
        plant_crawler(pb, 2 + i, x, y, ident, clock)
    ox = cx + 216 if cx + 175 < 248 else max(16, cx - 48)
    asleep = 6 - on_camera
    for i in range(asleep):
        plant_crawler(pb, 2 + on_camera + i, ox, cy + 32 + 32 * i, 1, 1,
                      awake=False)
    pb.memory[EC] = 8
    seen = {0: 0, 1: 0}
    before = loop_frames(pb)
    for _ in range(WINDOW):
        pb.tick()
        for slot in seen:
            if pb.memory[EN + slot * 28 + AI + 5] & BLOOMING:
                seen[slot] += 1
    loops = (loop_frames(pb) - before) & 0xFFFF
    depths = (depth(pb, 0), depth(pb, 1))
    pb.stop(save=False)
    return loops, depths, seen


def main():
    busy = busy_threshold()
    assert 0 < busy <= 6, f"FOLD_BLOOM_BUSY {busy}: this contract plants 6"

    loops, depths, seen = run(on_camera=6)
    print(f"[fold-bloom-busy] six on camera: loops={loops}/{WINDOW} "
          f"depths={depths} bloom_frames={seen[0]},{seen[1]}", flush=True)
    assert depths == (3, 2), f"the valve must keep N: depths {depths}"
    assert seen == {0: 0, 1: 0}, f"a star bloomed in a busy room: {seen}"
    assert loops >= BUSY_FLOOR, (
        f"busy Fold Star room missed video rate: {loops}/{WINDOW}")

    loops3, depths3, seen3 = run(on_camera=3)
    print(f"[fold-bloom-busy] three on camera: loops={loops3}/{WINDOW} "
          f"depths={depths3} bloom_frames={seen3[0]},{seen3[1]}", flush=True)
    assert depths3 == (3, 2), f"depths {depths3}"
    assert seen3[0] >= 140 and seen3[1] >= 100, (
        f"the valve blocked an ordinary room's bloom: {seen3}")
    assert loops3 >= BLOOM_FLOOR, (
        f"blooming Fold Star room missed video rate: {loops3}/{WINDOW}")
    print(f"[fold-bloom-busy] PASS busy room keeps {loops}/{WINDOW} with no "
          f"bloom; a 3-crawler room still blooms ({loops3}/{WINDOW})")


if __name__ == "__main__":
    main()
