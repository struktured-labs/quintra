#!/usr/bin/env python3
"""The PyBoy pilot gets past a target behind a crystal column (#1027).

Seed 0x5EED1234, Corvin, from the stage-4 Riftwild state: the route reaches
stage-5 room 87, whose last two hostiles include one in a pocket behind a
crystal column. Its only firing poses lie inside Corvin's retreat radius, so
the pilot shuttled 1-3 px across the radius line for the rest of the run
(2,000+ frames; qa_sweep's old exact-pose pos_stall never tripped). The #975
breaker fired, but its 40-frame perpendicular nudge resumed the shuttle.

Now break_dither also trips on net displacement over a window and detours
along the BFS route to a firing pose before handing back. This plays the
sweep task and requires that the pilot clears and leaves room 87 within
ROOM_BUDGET frames of entering it, with no pos_stall reported there.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_shuttle_column.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402

SEED = 0x5EED1234
STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-04-corvin.pyboy"
ROOM = 87
ROOM_BUDGET = 2500   # fixed pilot: 1,796 frames from entry to exit
FRAMES = 6000        # entry is at ~1,940; the old pilot never left


def main() -> int:
    out = ROOT / "tmp/pilot-shuttle-column"
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                kind="riftwild", name="corvin-s4r-5eed1234", run_seed=SEED,
                frames=FRAMES, shot_every=FRAMES, out=str(out))
    result = qa_sweep.run_task(task)
    events = result.get("events", [])
    errors = [e for e in events if e["kind"] == "task_error"]
    if errors:
        print(f"FAIL task error: {errors[0]['detail']}")
        return 1
    entered = left = None
    for e in events:
        if e["kind"] != "room":
            continue
        new = e["detail"].split("->")[1]
        if new.startswith(f"({ROOM},") and entered is None:
            entered = e["frame"]
        elif entered is not None and left is None and not new.startswith(f"({ROOM},"):
            left = e["frame"]
    stalls = [e for e in events if e["kind"] in ("pos_stall", "no_progress")
              and f"({ROOM}," in e["detail"]]
    ok = True
    print(f"room {ROOM}: entered {entered}, left {left}, stalls {len(stalls)}")
    if entered is None:
        print(f"FAIL the route never reached room {ROOM}: the fixture moved")
        return 1
    if left is None or left - entered > ROOM_BUDGET:
        print(f"FAIL the pilot stayed in room {ROOM} more than {ROOM_BUDGET} frames")
        ok = False
    if stalls:
        print(f"FAIL stall reported in room {ROOM}: {stalls[0]}")
        ok = False
    print("[pilot-shuttle-column] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
