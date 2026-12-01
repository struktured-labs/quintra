#!/usr/bin/env python3
"""Record the Shadow Keep Reaper fight as a 4x GIF and a PNG strip.

    QUINTRA_TEST_ROM=<rom> capture_reaper_animation.py <out-dir> <label>

Headless. The champion stands still with health topped up, so the clip
shows the Reaper's own motion: idle, teleport, and volley.
"""
import sys
from pathlib import Path

from PIL import Image

from test_boss_identity import enter_boss, PL

SCALE = 4
FRAMES = 300          # five seconds: three teleports at 84 ticks each
STRIP_EVERY = 6       # one strip cell every tenth of a second


def main():
    out, label = Path(sys.argv[1]), sys.argv[2]
    out.mkdir(parents=True, exist_ok=True)
    pb, boss = enter_boss(5, keep_open=True)
    shots = []
    for _ in range(FRAMES):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick(1, render=True, sound=False)
        shots.append(pb.screen.image.convert("RGB").copy())
    pb.stop(save=False)
    big = [s.resize((s.width * SCALE, s.height * SCALE), Image.NEAREST)
           for s in shots]
    # 30 fps GIF (every second frame); GIF timing is in 10 ms steps.
    big[0].save(out / f"reaper-{label}.gif", save_all=True,
                append_images=big[2::2], duration=30, loop=0)
    # Strip: the stretch around the first teleport, cropped to the arena.
    cells = big[48:48 + 12 * STRIP_EVERY:STRIP_EVERY]
    strip = Image.new("RGB", (cells[0].width * 6, cells[0].height * 2))
    for i, cell in enumerate(cells):
        strip.paste(cell, ((i % 6) * cell.width, (i // 6) * cell.height))
    strip.save(out / f"reaper-{label}-strip.png")
    print(f"wrote {out}/reaper-{label}.gif and reaper-{label}-strip.png")


if __name__ == "__main__":
    main()
