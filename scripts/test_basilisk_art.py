#!/usr/bin/env python3
"""Basilisk body art holds still and never tears (#322 sprite audit).

1. Grid contract: idle, sway and fire share one coil. Rows 22..31 (the
   lowest loop) differ by at most 4 pixels per row between poses, so the base
   no longer jumps when drift toggles idle/sway every 16 frames (the previous
   art moved 7-20 pixels a row).
2. Live ROM: each tier drifts, charges, fires and turns around; the 16 body
   sprites in real OAM always share one facing, palette and pose. room_draw
   holds VBlank OAM DMA off while it builds the frame, so a lag frame shows
   the previous whole frame instead of half of each.
"""
import json
from pathlib import Path

from capture_basilisk_sheet import TIERS, run_tier

ROOT = Path(__file__).resolve().parent.parent
GRIDS = json.loads((ROOT / "scripts/basilisk_art_grids.json").read_text())


def check_grids():
    for t in ("t1", "t2", "t3"):
        idle = GRIDS["tiers"][t]["idle"]
        for pose in ("walk", "fire"):
            other = GRIDS["tiers"][t][pose]
            for r in range(22, 32):
                d = sum(a != b for a, b in zip(idle[r], other[r]))
                assert d <= 4, f"{t} {pose} row {r}: coil differs by {d} px"
    print("grids: coil base stable across poses")


def check_live():
    for name, eid, cool in TIERS:
        crops, _, torn = run_tier(eid, cool)
        fired = any(ph == 2 for _, ph, _ in crops)
        assert fired, f"{name}: never reached the beam phase"
        assert torn == 0, f"{name}: {torn} torn OAM frames"
        print(f"{name}: {len(crops)} distinct frames, fired, 0 torn")


if __name__ == "__main__":
    check_grids()
    check_live()
    print("PASS test_basilisk_art")
