#!/usr/bin/env python3
"""#1178: a hero whose feet overlap spikes can still route off them.

move_walkable admits hazard tiles only when room.c's hazard point (x + 8,
y + 12) is on one. Knocked to a pose whose feet box overlapped spikes while
that point stayed on plain floor, the hero's own cell read as solid, every
route search failed from it, and _controller_action held no input for 2,000
frames among 13 bodies (stage-5 room 87, Normal Wolfkin, beta110 sweep).
controller_action now adds unstick_step when it would hold still in such an
illegal pose.

  1. unstick_step: at room 87's stuck pose it steps to a legal pose; at a
     legal pose it does nothing (CONTROL).
  2. Live: Normal Wolfkin from the after-stage-4 Riftwild state clears room
     87 with no pos_stall there.

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_pilot_spike_edge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402

FAILS: list[str] = []
SPIKES = 31                 # BGT_SPIKES (src/render/tiles.h)
ROOM = 87
FRAMES = 5200               # main left room 87 at 6151 after a 2,000-frame freeze


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def units() -> None:
    print("[units] unstick_step at a spike edge")
    tiles = [1] * (pilot.ROOM_W * pilot.ROOM_H)
    # Room 87's spike block round the stuck pose (cols 12-15, rows 2-6).
    for x, y in ((14, 2), (15, 2), (13, 4), (14, 4), (15, 4), (14, 5),
                 (15, 5), (14, 6), (15, 6)):
        tiles[y * pilot.ROOM_W + x] = SPIKES
    # Room 87's stuck pose: feet corner (x+13, y+8) = (115, 39) is on the
    # spikes at (13, 4); the hazard point (110, 43) is on (13, 5), floor.
    edge = {"x": 102, "y": 31, "tiles": tiles}
    pilot._move["walkable"] = pilot.move_walkable(edge, set())
    step = pilot.unstick_step(edge)
    dx, dy = pilot.pad_delta(step)
    legal = [d for d in range(1, pilot.UNSTICK_MAX + 1)
             if pilot.pose_open(edge, 102 + dx * d, 31 + dy * d)]
    check(step != 0 and bool(legal),
          f"the spike-edge pose heads for a legal pose ({step:#04x}, "
          f"{legal[:1]} px)")
    clear = {"x": 60, "y": 60, "tiles": tiles}
    pilot._move["walkable"] = pilot.move_walkable(clear, set())
    check(pilot.unstick_step(clear) == 0,
          "CONTROL: a legal pose is left alone")
    pilot._move["walkable"] = pilot.WALKABLE


PHASES = 4   # start delays tried when the pilot dies before room 87


def run_from(delay: int) -> list:
    """The task with the pilot's start delayed `delay` frames after the
    state loads. The walk to room 87 is lag-phase fragile (#1550: Wolfkin
    died on Riftwild screen 3 at delays 0 and 3 and reached room 87 at 1, 2,
    4 and 5, on a build whose change never ran there)."""
    import qa_sweep
    from pyboy import PyBoy
    state = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-04-wolfkin.pyboy"
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(state),
                kind="riftwild", name="spike-edge-wolfkin", run_seed=None,
                frames=FRAMES, shot_every=FRAMES,
                out=str(ROOT / "tmp/pilot-spike-edge"))
    load, tick = PyBoy.load_state, PyBoy.tick

    def delayed(pb, f):
        r = load(pb, f)
        for _ in range(delay):
            tick(pb)
        return r
    PyBoy.load_state = delayed
    try:
        return qa_sweep.run_task(task).get("events", [])
    finally:
        PyBoy.load_state = load


def live() -> None:
    print(f"[live] Normal Wolfkin, after-stage-4 Riftwild, room {ROOM}")
    # The contract is the pilot inside room 87, not the walk to it: a death
    # before the room retries one frame later.
    for delay in range(PHASES):
        events = run_from(delay)
        reached = any(e["kind"] == "room"
                      and e["detail"].split("->")[1].startswith(f"({ROOM},")
                      for e in events)
        if reached or not any(e["kind"] == "death" for e in events):
            break
    if delay:
        print(f"  the walk reached room {ROOM} with a {delay}-frame start delay")
    errors = [e["detail"] for e in events if e["kind"] == "task_error"]
    rooms = [e for e in events if e["kind"] == "room"]
    entered = next((e["frame"] for e in rooms
                    if e["detail"].split("->")[1].startswith(f"({ROOM},")), None)
    left = next((e["frame"] for e in rooms
                 if e["detail"].split("->")[0].startswith(f"({ROOM},")), None)
    stalls = [e for e in events if e["kind"] == "pos_stall"
              and f"({ROOM}," in e["detail"]]
    print(f"  entered {entered}, left {left}, room-{ROOM} pos_stalls {len(stalls)}")
    check(not errors, f"no task error ({errors[:1]})")
    check(entered is not None, f"fixture: the route reaches room {ROOM}")
    check(not stalls, f"no pos_stall in room {ROOM}")
    check(left is not None, f"room {ROOM} is cleared within {FRAMES} frames")


def main() -> int:
    units()
    live()
    print(f"[pilot-spike-edge] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
