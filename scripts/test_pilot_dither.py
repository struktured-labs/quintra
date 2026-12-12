#!/usr/bin/env python3
"""The PyBoy pilot breaks a 1-2 px route shuttle (#975).

route_to_hostile can reverse every beat: the nearest of two sleeping Hornets
swaps with each 1 px step (Corvin, stage-1 court room 3), or a target bobbing
1 px across a firing-lane boundary moves the best firing pose from side to
side (a Mirror Moth in stage-4 court room 70). The Normal QA sweep logged
1,000+ frames on one 16 px cell, no attack, until the task ended.

break_dither() watches the pose. After DITHER_FRAMES route-only beats inside
a DITHER_BOX px box it holds the latest step for DITHER_COMMIT beats. Firing,
an empty room, or real movement reset the watch. This drives it on synthetic
observations. No ROM.

  uv run --with pyboy python scripts/test_pilot_dither.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_A, ACTION_DOWN, ACTION_UP)

HOSTILE = [{"x": 72, "y": 112}]


def obs(x, y, hostiles=HOSTILE):
    return {"x": x, "y": y, "hostiles": hostiles}


def shuttle(beats, fire_every=0):
    """Feed the y 68-70 UP/DOWN shuttle; return the actions passed on."""
    out = []
    y, step = 69, ACTION_UP
    for i in range(beats):
        action = step | (ACTION_A if fire_every and i % fire_every == 0 else 0)
        got = pilot.break_dither(obs(186, y), action)
        out.append(got)
        moved = got & 0x0F
        y += -1 if moved == ACTION_UP else 1 if moved == ACTION_DOWN else 0
        if y <= 68:
            step = ACTION_DOWN
        elif y >= 70:
            step = ACTION_UP
    return out


def check(label, ok):
    print(f"{'PASS' if ok else 'FAIL'} {label}")
    return ok


def main() -> int:
    results = []
    frames, commit = pilot.DITHER_FRAMES, pilot.DITHER_COMMIT

    pilot.reset_pilot()
    out = shuttle(frames + commit + 5)
    # The first beat only opens the box, so the commit starts one beat late.
    held = out[frames + 1:frames + 1 + commit]
    results.append(check(
        f"a {frames}-beat shuttle commits one step for {commit} beats",
        len(set(held)) == 1 and held[0] in (ACTION_UP, ACTION_DOWN)))
    results.append(check(
        "before the limit every beat passes through",
        len(set(out[:frames])) == 2))

    pilot.reset_pilot()
    out = shuttle(4 * frames, fire_every=30)
    results.append(check(
        "a hero firing in place is never overridden",
        all(a & ACTION_A or a in (ACTION_UP, ACTION_DOWN) for a in out)
        and pilot._dither["commit"] == 0))

    pilot.reset_pilot()
    got = [pilot.break_dither(obs(186, 69, []), ACTION_UP)
           for _ in range(2 * frames)]
    results.append(check("an empty room never commits",
                         set(got) == {ACTION_UP}
                         and pilot._dither["commit"] == 0))

    pilot.reset_pilot()
    # Walking a straight line leaves the box: no commit.
    got = [pilot.break_dither(obs(186, 69 + i // 2), ACTION_DOWN)
           for i in range(2 * frames)]
    results.append(check("steady travel never commits",
                         pilot._dither["commit"] == 0
                         and set(got) == {ACTION_DOWN}))

    pilot.reset_pilot()
    shuttle(frames + 2)
    committed = pilot._dither["commit"]
    after = pilot.break_dither(obs(186, 69), ACTION_UP | ACTION_A)
    results.append(check(
        "an attack beat cancels a running commit",
        committed > 0 and after == ACTION_UP | ACTION_A
        and pilot._dither["commit"] == 0))

    pilot.reset_pilot()
    results.append(check("reset_pilot clears the watch",
                         pilot._dither == {"box": None, "beats": 0,
                                           "commit": 0, "pad": 0}))

    src = (ROOT / "scripts/run_pyboy_checkpoints.py").read_text()
    results.append(check(
        "_pilot_action filters the controller through break_dither",
        "break_dither(obs, _controller_action(obs, elapsed))" in src))

    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
