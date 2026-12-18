#!/usr/bin/env python3
"""qa_sweep's lcd_blank detector (stage 4-5 QA sweep).

lcd_blank(mem, screen) is True when a play screen shows the hero nothing:
the LCD is off (LCDC 0xFF40 bit 7 clear) or the frame is one flat colour.
It is False for an ordinary lit frame, and for a mostly flat frame with a
single other pixel (a hero on a dark floor is still a picture). The event
fires at one second: the stage 4-5 sweep found a 104-frame white stretch at
a Riftwild -> dungeon entry (#1040), which a two-second bar missed.
seed_forced_regen names the blank that only a --seeds rewrite causes: the
law-lock cache keyed on the state's old seed, rebuilt in the next room
(stage-8 court, 58-88 frames against 27). A stage change still counts. No ROM.

  uv run --with numpy python3 scripts/test_qa_sweep_lcd_blank.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_sweep import LCD_BLANK_FRAMES, lcd_blank, seed_forced_regen  # noqa: E402


class Screen:
    def __init__(self, arr):
        self.ndarray = arr


def frame(fill=(16, 16, 16, 255)):
    return np.tile(np.array(fill, dtype=np.uint8), (144, 160, 1))


def main() -> int:
    on, off = {0xFF40: 0x91}, {0xFF40: 0x11}
    flat = Screen(frame())
    pic = frame()
    pic[70, 80] = (240, 240, 240, 255)
    lit = Screen(pic)
    cases = [
        ("LCD off reads blank even over an old picture", lcd_blank(off, lit), True),
        ("LCD on with one flat colour reads blank", lcd_blank(on, flat), True),
        ("LCD on with a single other pixel is a picture", lcd_blank(on, lit), False),
        ("threshold is one second", LCD_BLANK_FRAMES, 60),
        # law seed, law tag, run seed, bosses_beaten, reseeded
        ("a reseeded task whose cache still holds the old seed is the harness's rebuild",
         seed_forced_regen(0x1111, 8, 0xBEEF, 7, True), True),
        ("a warm cache is not", seed_forced_regen(0xBEEF, 8, 0xBEEF, 7, True), False),
        ("a stale tag is a real stage change, paid in play too",
         seed_forced_regen(0x1111, 7, 0xBEEF, 7, True), False),
        ("a task on the state's own seed is never the harness's",
         seed_forced_regen(0x1111, 8, 0xBEEF, 7, False), False),
        ("the tag wraps like the cart's u8", seed_forced_regen(1, 0, 2, 255, True), True),
    ]
    bad = 0
    for label, got, want in cases:
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {label} (got {got})")
    print("[qa-sweep-lcd-blank]", "PASS" if not bad else f"FAIL {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
