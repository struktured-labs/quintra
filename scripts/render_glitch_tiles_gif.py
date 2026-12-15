#!/usr/bin/env python3
"""Record a GIF of a #1299 corrupted decoy plate from the real cartridge.

A stage 5 Rune Sequence court with two decoys: the decoy stutters every 32
frames among the real plates, then the hero walks onto it, takes its status
and the decoy discharges to floor.

    uv run --with pyboy --with pillow python scripts/render_glitch_tiles_gif.py OUT.gif
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_glitch_tiles as t  # noqa: E402

STAGE, SEED, CELL = 4, 0x1299ABCD, 1   # stage 5: two Confusion decoys
SCALE = 3


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "glitch_tiles.gif")
    pb = t.generated_room(STAGE, seed=SEED, local_room=CELL, keep_running=True)
    frames = []

    def grab(n, hold=None):
        for k in range(n):
            if hold:
                pb.button_press(hold)
            pb.memory[t.PL + 15] = max(pb.memory[t.PL + 15], 0)
            pb.tick()
            if k % 2 == 0:
                frames.append(pb.screen.image.convert("RGB").resize(
                    (160 * SCALE, 144 * SCALE), 0))
        if hold:
            pb.button_release(hold)

    try:
        t.clear_hostiles(pb)
        got = t.decoys(pb)
        assert got, "no decoy in the GIF room"
        _, x, y = got[0]
        # Stand three tiles left of the decoy, on its row.
        t.put16(pb, t.PL + 9, (x - 3) * 8 - 8)
        t.put16(pb, t.PL + 11, y * 8 - 12)
        for _ in range(90):         # let the camera settle on the core
            pb.tick()
        grab(96)                    # three stutters
        grab(26, "right")           # walk onto it
        status = pb.memory[t.STATUS_KIND]
        grab(60)                    # the status lands, the decoy is floor
        grab(40, "up")              # controls under the condition
        print(f"[glitch-gif] decoy ({x},{y}) gave status {status}; "
              f"tile now {pb.memory[t.TM + y * 20 + x]}")
    finally:
        pb.stop(save=False)
    frames[0].save(out, save_all=True, append_images=frames[1:],
                   duration=33, loop=0, optimize=True)
    print(f"[glitch-gif] wrote {out} ({len(frames)} frames)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
