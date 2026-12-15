#!/usr/bin/env python3
"""ROM contract (#1300): Hexa Dragmar's carapace keeps its look.

The carapace is bank-1 BG art (hexa_bg.c) drawn through bank-1 attributes
with BG palettes 5 (body) and 6 (spotlight / core). Two paths used to put
default bank-0 attributes over it, so those cells showed whatever bank-0
tiles 40..55 held (HUD offer icons, Compass glyphs):

  * closing the Pack (START) or the map (SELECT): the resume path redraws
    the room without the sanctum's attribute stamp;
  * an arrival-label countdown carried in from the room before: when it
    ends, stream_wide_row(1) redraws row 1 (the carapace's top edge).

  uv run --with pyboy --with pillow python scripts/test_hexa_carapace.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402

SCREEN_ROOM = 5


def carapace_faults(m):
    """Carapace cells (BG ids 40..55) not drawn from bank 1 with palette 5/6."""
    base = 0x9C00 if m[0xFF40] & 0x08 else 0x9800
    cells = bad = 0
    for y in range(16):
        for x in range(20):
            if 40 <= m[0, base + y * 32 + x] <= 55:
                cells += 1
                attr = m[1, base + y * 32 + x]
                if not attr & 0x08 or (attr & 7) not in (5, 6):
                    bad += 1
    return cells, bad


def main():
    pb = th.qualified_sanctum()
    m = pb.memory
    fails = []
    try:
        cells, bad = carapace_faults(m)
        if cells < 100 or bad:
            fails.append(f"entry: {bad} of {cells} carapace cells wrong")
        worst = 0
        for _ in range(600):
            th.hold_safe(pb)
            pb.tick()
            worst = max(worst, carapace_faults(m)[1])
        print(f"fight, 600 frames: worst {worst} of {cells} cells wrong")
        if worst:
            fails.append(f"fight: up to {worst} carapace cells lost their bank-1 art")
        for button, name in (("start", "Pack"), ("select", "map")):
            th.press(pb, button)
            for _ in range(120):
                th.hold_safe(pb)
                pb.tick()
            opened = m[th.SCREEN] != SCREEN_ROOM
            th.press(pb, button)
            for _ in range(240):
                th.hold_safe(pb)
                pb.tick()
                if m[th.SCREEN] == SCREEN_ROOM and m[th.HEXA_ON]:
                    break
            for _ in range(60):
                th.hold_safe(pb)
                pb.tick()
            back = m[th.SCREEN] == SCREEN_ROOM and m[th.HEXA_ON] == 1
            _, bad = carapace_faults(m)
            print(f"{name}: opened {opened}, back in the sanctum {back}, {bad} of {cells} cells wrong")
            if not (opened and back):
                fails.append(f"{name}: did not open and return to the sanctum")
            if bad:
                fails.append(f"{name}: {bad} carapace cells lost their bank-1 art")
    finally:
        pb.stop(save=False)
    for f in fails:
        print("FAIL:", f)
    print("PASS" if not fails else f"FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
