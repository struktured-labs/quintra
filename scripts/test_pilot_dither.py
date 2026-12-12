#!/usr/bin/env python3
"""The PyBoy pilot breaks a stall in one spot (#975).

route_to_hostile can reverse every beat: the nearest of two sleeping Hornets
swaps with each 1 px step (stage-1 court room 3), or a target bobbing 1 px
across a firing-lane boundary moves the best firing pose from side to side
(stage-4 court room 66). It can also push into a wall it cannot pass (stage-4
room 70: UP at (92,40) for the whole run). The Normal QA sweep logged 1,000+
frames in one 16 px cell with live hostiles and no kill.

break_dither() watches the pose. After DITHER_FRAMES frames inside a
DITHER_BOX px box with no kill, it commits for DITHER_COMMIT frames to a
direction that really moves: a perpendicular first (toward the nearest
hostile), then the opposite. Attack bits pass through. A kill, a new room, an
empty room, a Colossus or real movement restart the watch. This drives it on
synthetic observations. No ROM.

  uv run --with pyboy python scripts/test_pilot_dither.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_A, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP)

TILES = [1] * (20 * 17)
HOSTILES = [{"x": 40, "y": 112}, {"x": 40, "y": 24}]


def obs(x, y, hostiles=HOSTILES, room=3):
    return {"x": x, "y": y, "hostiles": hostiles, "tiles": TILES, "room": room}


def shuttle(frames, fire_every=0, hostiles=HOSTILES, x=100):
    """Feed a y 68-70 UP/DOWN shuttle; return the actions passed on."""
    out = []
    y, step = 69, ACTION_UP
    for t in range(frames):
        action = step | (ACTION_A if fire_every and t % fire_every == 0 else 0)
        got = pilot.break_dither(obs(x, y, hostiles), action, t)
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
    limit, commit = pilot.DITHER_FRAMES, pilot.DITHER_COMMIT

    pilot.reset_pilot()
    out = shuttle(limit + commit + 5)
    results.append(check(
        "before the limit every frame passes through",
        set(out[:limit]) == {ACTION_UP, ACTION_DOWN}))
    held = out[limit:limit + commit]
    results.append(check(
        f"a {limit}-frame shuttle commits a perpendicular toward the nearest "
        f"hostile for {commit} frames",
        held == [ACTION_LEFT] * commit))

    pilot.reset_pilot()
    out = shuttle(limit + commit, fire_every=30)
    results.append(check(
        "attack bits pass through a commit",
        all(a == ACTION_LEFT | ACTION_A for a in out[limit:limit + commit]
            if a & ACTION_A)
        and any(a == ACTION_LEFT | ACTION_A for a in out[limit:])))

    # Pinned against the room's top edge, pushing UP: the step goes nowhere,
    # so the escape is the perpendicular toward the hostile, not UP again.
    pilot.reset_pilot()
    got = [pilot.break_dither(obs(100, 0), ACTION_UP, t)
           for t in range(limit + 2)]
    results.append(check("a hero pinned on a wall escapes sideways",
                         got[limit] == ACTION_LEFT))

    pilot.reset_pilot()
    got = [pilot.break_dither(obs(100, 69, []), ACTION_UP, t)
           for t in range(2 * limit)]
    results.append(check("an empty room never commits",
                         set(got) == {ACTION_UP}
                         and pilot._dither["commit"] == 0))

    pilot.reset_pilot()
    giant = [{"x": 40, "y": 112, "giant": True}]
    out = shuttle(2 * limit, hostiles=giant)
    results.append(check("a Colossus fight never commits",
                         set(out) == {ACTION_UP, ACTION_DOWN}))

    pilot.reset_pilot()
    got = [pilot.break_dither(obs(100, 20 + t // 2), ACTION_DOWN, t)
           for t in range(2 * limit)]
    results.append(check("steady travel never commits",
                         set(got) == {ACTION_DOWN}))

    # A kill is progress: the watch restarts, so no commit at the old limit.
    pilot.reset_pilot()
    got = []
    for t in range(limit + 50):
        hostiles = HOSTILES if t < limit // 2 else HOSTILES[:1]
        got.append(pilot.break_dither(obs(100, 69, hostiles), ACTION_UP, t))
    results.append(check("a kill restarts the watch",
                         set(got) == {ACTION_UP}))

    pilot.reset_pilot()
    got = []
    for t in range(limit + 50):
        room = 3 if t < limit // 2 else 4
        got.append(pilot.break_dither(obs(100, 69, room=room), ACTION_UP, t))
    results.append(check("a new room restarts the watch",
                         set(got) == {ACTION_UP}))

    pilot.reset_pilot()
    shuttle(limit + 2)
    pilot.reset_pilot()
    results.append(check("reset_pilot clears the watch",
                         pilot._dither["box"] is None
                         and pilot._dither["commit"] == 0
                         and pilot._dither["last_pad"] == 0))

    src = (ROOT / "scripts/run_pyboy_checkpoints.py").read_text()
    results.append(check(
        "_pilot_action filters the controller through break_dither",
        "break_dither(obs, _controller_action(obs, elapsed), elapsed)" in src))

    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
