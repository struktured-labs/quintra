#!/usr/bin/env python3
"""qa_sweep's pos_stall counts net displacement over a window (#1027).

The old detector needed 600 frames of one exact pose, so a pilot shuttling
1-3 px for 2,000+ frames (stage-5 room 87, seed 0x5EED1234) never tripped it.
pos_stall_step now reports a stall when a POS_STALL_FRAMES window ends within
POS_STALL_NET px of where it began and stays inside a POS_STALL_BOX px box.
Both stall events also name the room's puzzle lock and combat seal (#1064).
No ROM.

  python3 scripts/test_qa_sweep_pos_stall.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_sweep import (POS_STALL_BOX, POS_STALL_FRAMES, pos_stall_step,  # noqa: E402
                      stall_context)


def run(poses) -> list[int]:
    trail: list = []
    return [f for f, pose in enumerate(poses) if pos_stall_step(trail, f, pose)]


def check(label, ok):
    print(f"{'PASS' if ok else 'FAIL'} {label}")
    return ok


def main() -> int:
    n = POS_STALL_FRAMES
    still = [(100, 100)] * (2 * n + 2)
    jitter = [(175 + (f % 4), 198) for f in range(2 * n + 2)]   # room 87's bob
    travel = [(20 + f // 4, 100) for f in range(2 * n + 2)]
    wide = [(100 + (f % 60 if f % 120 < 60 else 60 - f % 60), 100)
            for f in range(2 * n + 2)]                           # 60 px laps
    results = [
        check("a hero standing still stalls once per window", run(still) == [n, 2 * n + 1]),
        check("a 1-3 px shuttle stalls (the old exact-pose rule missed it)",
              run(jitter) == [n, 2 * n + 1]),
        check("steady travel never stalls", run(travel) == []),
        check(f"a lap wider than {POS_STALL_BOX} px is a route, not a stall",
              run(wide) == []),
    ]
    # #1064: stall events carry the room's puzzle lock and combat seal.
    results += [
        check("a locked Prism room says so",
              stall_context(6, 1, 0) == "puzzle prism locked 1 sealed 0"),
        check("a sealed plain court says so",
              stall_context(0, 0, 1) == "puzzle none locked 0 sealed 1"),
        check("an unknown kind prints its number", stall_context(42, 0, 0).startswith("puzzle 42 ")),
    ]
    src = (Path(__file__).resolve().parent / "qa_sweep.py").read_text()
    results.append(check("both stall events append the context",
                         '{len(live)} {context()}"' in src
                         and '"no_progress", f"room {key} {context()}"' in src))
    results.append(check("run_task feeds every play frame to pos_stall_step",
                         "if pos_stall_step(stall_trail, frame, pose) and live:" in src))
    print(f"[qa-sweep-pos-stall] {sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
