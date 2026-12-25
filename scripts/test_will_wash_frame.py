#!/usr/bin/env python3
"""#1188: a Will MAX art's palette wash, and its restore, land on one frame.

wash() and unwash() recolour the floor and wall slots. palette_bg_load wrote
palette RAM at once, wherever the beam was, so a wash that began mid-frame
showed only below that line for its first frame (lane3's stage 5-9 QA
sweep: Vespine's magenta from scanline 86 down). They now set
palette_bg_defer and let the VBlank heal write the slots.

Each authored art (Sauran, Vespine, Corvin, Wolfkin) is cast in a cleared
arena. A field row "changed" when its most common colour differs from the
same row and its neighbours before the cast (sprites cover too little of a
row to move it).
No frame may show a split: some rows changed and some not.

    uv run --with "pyboy==2.7.0" --with pillow python scripts/test_will_wash_frame.py
"""
from collections import Counter

from test_will_max import boot, clear_arena
from test_will_max import LEVEL_OFFSET, PLAYER
from test_will_max_v2 import LIVE, NAMES, arm

ROWS = range(16, 128)       # the arena field, under the top wall, above the HUD
MARGIN = 6                  # rows either way that a sprite or seam may account for


def row_colours(pb):
    img = pb.screen.image.convert("RGB")
    return [Counter(img.getpixel((x, y)) for x in range(8, 152, 2)).most_common(1)[0][0]
            for y in ROWS]


def cast(cid):
    name = NAMES[cid]
    pb = boot(cid)
    try:
        clear_arena(pb)
        pb.tick(12)
        base = row_colours(pb)
        arm(pb)
        # press_max's own ticks would hide the wash's first frame: press
        # here and sample every frame from the press on.
        pb.button_press("right")
        pb.button_press("a")
        frames, washed, split = 0, 0, []
        after = 0
        fired = live = False
        for _ in range(260):
            pb.tick()
            frames += 1
            if not fired and pb.memory[PLAYER + LEVEL_OFFSET] == 0:
                fired = True
                pb.button_release("a")
                pb.button_release("right")
            if frames == 30 and not fired:
                raise AssertionError(f"{name} MAX did not fire")
            rows = row_colours(pb)
            # The art shakes the screen a pixel or two, and a wall's edge with
            # it: a row is washed when its colour is not beside it either.
            changed = sum(1 for i, a in enumerate(rows)
                          if a not in base[max(0, i - 2):i + 3])
            if changed >= len(base) - MARGIN:
                washed += 1
            elif changed > MARGIN:
                split.append((frames, changed))
            if pb.memory[LIVE]:
                live = True
            elif live:
                after += 1          # the restore lands after the art ends
                if after > 8:
                    break
        assert live and after > 8, f"{name} art never ran to its end"
        print(f"  {name}: {washed} washed frames, {len(split)} split "
              f"{split[:4]}")
        return name, washed, split
    finally:
        pb.stop(save=False)


def main() -> int:
    fails = []
    for cid in (1, 4, 2, 0):
        name, washed, split = cast(cid)
        if not washed:
            fails.append(f"{name}: no frame showed the wash (the probe no longer sees it)")
        if split:
            fails.append(f"{name}: {len(split)} frames showed a half-washed field "
                         f"(frame, rows changed) {split[:4]}")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[will-wash-frame] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
