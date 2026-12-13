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
empty room, a Colossus or real movement restart the watch.

#1027: a pose back within JITTER_NET px of where it stood DITHER_FRAMES
frames ago also trips it, and with a known target (slot, class_id) the commit
detours along the BFS route to a firing pose and fires from the lane for
DETOUR_FRAMES. This drives it on synthetic observations. No ROM.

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
                         and pilot._dither["trail"] == []
                         and pilot._dither["detour"] is None
                         and pilot._dither["last_pad"] == 0))

    # #1027: a shuttle wider than DITHER_BOX that keeps coming back to where
    # it stood trips on net displacement (the box alone resets every lap).
    pilot.reset_pilot()
    got, y, step = [], 60, ACTION_DOWN
    for t in range(limit + 2):
        got.append(pilot.break_dither(obs(100, y), step, t))
        y += 1 if step == ACTION_DOWN else -1
        if y >= 60 + 30:                 # 30 px > DITHER_BOX; 60-frame lap
            step = ACTION_UP
        elif y <= 60:
            step = ACTION_DOWN
    results.append(check(
        f"a 30 px shuttle (box {pilot.DITHER_BOX}) back where it started "
        f"{limit} frames ago trips the breaker",
        pilot._dither["commit"] > 0))

    # #1027: with a known target the breaker detours to a firing pose: it
    # routes there (not the old perpendicular nudge), holds it for
    # DETOUR_FRAMES, and fires once the lane is open.
    target = [{"x": 120, "y": 40, "slot": 4, "kind": 17, "vx": 0, "vy": 0}]

    def seen(x, y):
        return dict(obs(x, y, target), class_id=2)

    pilot.reset_pilot()
    for t in range(limit):
        pilot.break_dither(seen(40, 100), ACTION_UP, t)
    route = pilot.route_to_hostile(seen(40, 100), target[0], pilot.FIRE_RANGES[2])
    first = pilot.break_dither(seen(40, 100), ACTION_UP, limit)
    results.append(check(
        "the breaker detours along the route to a firing pose",
        first & 0x0F == route and pilot._dither["detour"] == 4
        and pilot._dither["commit"] == pilot.DETOUR_FRAMES - 1))
    lane = pilot.hostile_firing_action(seen(120, 100), target[0], pilot.FIRE_RANGES[2])
    beats = [pilot.break_dither(seen(120, 100), ACTION_DOWN, limit + 1 + k)
             for k in range(8)]
    results.append(check(
        "in a lane the detour fires at the target",
        lane and all(b & ACTION_A for b in beats)
        and any(b & 0x0F == lane for b in beats)))
    beats = [pilot.break_dither(seen(120, 100), ACTION_DOWN, limit + 9 + k)
             for k in range(3)]
    gone = pilot.break_dither(dict(obs(120, 100, [{"x": 40, "y": 24, "slot": 1}]),
                                   class_id=2), ACTION_DOWN, limit + 20)
    results.append(check(
        "the detour ends when its target dies",
        gone == ACTION_DOWN and pilot._dither["detour"] is None
        and pilot._dither["commit"] == 0))

    src = (ROOT / "scripts/run_pyboy_checkpoints.py").read_text()
    results.append(check(
        "_pilot_action filters the controller through break_dither",
        "break_dither(obs, _controller_action(obs, elapsed), elapsed)" in src))

    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
