#!/usr/bin/env python3
"""#740: the HUD's MP digit must not run into the next HUD cell.

One-digit MP sits in HUD col 8 with col 9 blank, so an MP of 8 never reads
as "8FREEMP" against a notice word or the weapon box. (FREEMP itself is
two-toned FREE|MP by hud_notice_tone.c.)

The stage state comes from `make stage-states` (tmp/stage-states).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-stage-01-court-wolfkin.pyboy"
WIN = 0x9C00


def tile_id(name):
    hdr = (ROOT / "src/render/tiles.h").read_text()
    return int(re.search(rf"#define {name}\s+(\d+)", hdr).group(1))


def main():
    if not STATE.exists():
        print(f"[readability] FAIL missing stage state (make stage-states): {STATE.name}")
        sys.exit(1)
    blank, digit0 = tile_id("HUD_BLANK"), tile_id("HUD_DIGIT_0")
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        obs = env.load_state(STATE)
        for _ in range(5):
            obs, *_ = env.step(0, 4)
        m = env.pb.memory
        mp = obs["mp"]
        cells = [m[0, WIN + x] for x in (8, 9)]
    finally:
        env.close()
    print(f"[readability] #740 MP {mp}: HUD cols 8-9 {cells}")
    if mp >= 10:
        print(f"[readability] FAIL fixture needs a one-digit MP, has {mp}")
        sys.exit(1)
    if cells != [digit0 + mp, blank]:
        print(f"[readability] FAIL #740: one-digit MP must read [digit, blank] "
              f"in cols 8-9, got {cells}")
        sys.exit(1)
    print("[readability] PASS #740 one-digit MP leaves col 9 blank")


if __name__ == "__main__":
    main()
