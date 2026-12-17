#!/usr/bin/env python3
"""qa_sweep's pos_stall counts net displacement over a window (#1027).

The old detector needed 600 frames of one exact pose, so a pilot shuttling
1-3 px for 2,000+ frames (stage-5 room 87, seed 0x5EED1234) never tripped it.
pos_stall_step now reports a stall when a POS_STALL_FRAMES window ends within
POS_STALL_NET px of where it began and stays inside a POS_STALL_BOX px box.
Both stall events also name the room's puzzle lock and combat seal (#1064).
The window restarts while the cart holds the hero for a major-item ceremony
(#1146: a Warden fight on one spot plus the ~175 held frames read as a
pos_stall on Riftwild screen 3). No ROM.

  python3 scripts/test_qa_sweep_pos_stall.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_sweep import (POS_STALL_BOX, POS_STALL_FRAMES, pos_stall_hold,  # noqa: E402
                      pos_stall_progress, pos_stall_step, stall_context)


def run(poses, held=frozenset(), hurt=frozenset()) -> list[int]:
    """Frames that report a stall; ``held`` frames are ceremony frames and
    ``hurt`` frames deal real damage, fed the way run_task feeds them."""
    trail: list = []
    return [f for f, pose in enumerate(poses)
            if not pos_stall_hold(trail, f in held)
            and not pos_stall_progress(trail, f in hurt)
            and pos_stall_step(trail, f, pose)]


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
    # A melee hero landing hits from one spot (the stage-7 golem's flank)
    # is fighting, not stuck: each damaging frame restarts the window.
    every_200 = frozenset(range(0, 2 * n + 2, 200))
    results += [
        check("a still hero landing a hit every 200 frames never stalls",
              run(still, hurt=every_200) == []),
        check("one hit only restarts the window: a still hero stalls a window later",
              run(still, hurt={10}) == [n + 11]),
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
    # #1146: the Riftwild screen-3 case. A fight on one spot (pose back
    # where it was) runs 430 frames, then the ceremony holds the hero 120
    # frames and the dialog and reload about 55 more, then the route moves on.
    fight = [(58 + (f % 30 if f % 60 < 30 else 30 - f % 30) // 3, 16) for f in range(430)]
    frozen = [(74, 13)] * 175
    moving = [(74 - f, 13) for f in range(60)]
    poses = fight + frozen + moving
    ceremony = frozenset(range(430, 550))
    results += [
        check("without the hold the fight plus the ceremony reads as a stall "
              "(the #1146 false report)", run(poses) != []),
        check("a major-item ceremony restarts the window: no stall", run(poses, ceremony) == []),
        check("a hero still for a full window after a ceremony still stalls",
              run([(74, 13)] * (130 + n + 2), frozenset(range(120))) == [120 + n]),
        check("pos_stall_hold clears the trail only while held",
              pos_stall_hold(trail := [(0, 1, 2)], False) is False and trail == [(0, 1, 2)]
              and pos_stall_hold(trail, True) is True and trail == []),
    ]
    results.append(check("run_task feeds every play frame outside a ceremony, and every "
                         "damaging frame, to the pos_stall window",
                         "held = reward_at is not None and bool(mem[reward_at])" in src
                         and "if (not pos_stall_hold(stall_trail, held)\n"
                             "                        and not pos_stall_progress(stall_trail, hurt)\n"
                             "                        and pos_stall_step(stall_trail, frame, pose) and live):" in src
                         and src.index("hurt = progress_step(hp_low, live, moved is not None)")
                         < src.index("not pos_stall_progress(stall_trail, hurt)")
                         and 'reward_at = sym("_room_major_reward_pending")' in src))
    print(f"[qa-sweep-pos-stall] {sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
