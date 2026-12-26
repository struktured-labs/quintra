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
FRAMES = 6000               # main left room 87 at 6151 after a 2,000-frame freeze
# 6000, not 5200: the route there and the room itself are frame-phase
# sensitive. On #1541's build a run started 0..3 ticks later left room 87
# at 5262 / 4124 / 3931 / 4324, none of them stalled. The freeze still fails
# it (6151), and "no pos_stall" below is the direct check.
PHASES = range(8)           # start phases the run tries, in order (#1454): the
                            # route out of the Riftwild dies at some phases and
                            # which ones moves with code size (main c2195bb67:
                            # 2 and 3 die; #1454's build: 0 dies). The checks
                            # are made on the first phase whose run gets
                            # through room 87. A death on the way or inside is
                            # the fight's; a stall there fails on any phase.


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


def live() -> None:
    print(f"[live] Normal Wolfkin, after-stage-4 Riftwild, room {ROOM}")
    import qa_sweep
    state = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-04-wolfkin.pyboy"
    stalls, reached = [], False
    for phase in PHASES:
        task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(state),
                    kind="riftwild", name=f"spike-edge-wolfkin-p{phase}", run_seed=None,
                    frames=FRAMES, shot_every=FRAMES, phase_ticks=phase,
                    out=str(ROOT / "tmp/pilot-spike-edge"))
        events = qa_sweep.run_task(task).get("events", [])
        errors = [e["detail"] for e in events if e["kind"] == "task_error"]
        rooms = [e for e in events if e["kind"] == "room"]
        entered = next((e["frame"] for e in rooms
                        if e["detail"].split("->")[1].startswith(f"({ROOM},")), None)
        deaths = [e["frame"] for e in events if e["kind"] == "death"]
        print(f"  phase {phase}: entered {entered}, death {deaths[:1]}")
        reached |= entered is not None
        left = next((e["frame"] for e in rooms
                     if e["detail"].split("->")[0].startswith(f"({ROOM},")), None)
        stalls += [e for e in events if e["kind"] == "pos_stall"
                   and f"({ROOM}," in e["detail"]]
        if left is not None or errors or stalls:
            break
    print(f"  entered {entered}, left {left}, room-{ROOM} pos_stalls {len(stalls)}")
    check(not errors, f"no task error ({errors[:1]})")
    check(reached, f"fixture: the route reaches room {ROOM}")
    check(not stalls, f"no pos_stall in room {ROOM}")
    check(left is not None, f"room {ROOM} is cleared within {FRAMES} frames")


def main() -> int:
    units()
    live()
    print(f"[pilot-spike-edge] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
