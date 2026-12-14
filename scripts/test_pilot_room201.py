#!/usr/bin/env python3
"""The PyBoy pilot clears stage-9 room 201 without a left/right dither (#1186).

Normal Wolfkin from the stage-9 entry state (the qa_sweep task
normal-wolfkin-s9-entry) reaches room 201, whose Fold Stars stack at about
(88,168) under a floor ledge. The pilot stood at (112,152) pressing LEFT and
RIGHT with no swing: the route to a firing pose cut through the 24 px retreat
radius, so each step turned round, and stacked stars kept restarting the
dither watch (qa_sweep pos_stall at 4,235 and 4,836; it left at 5,564).
test_pilot_dither_1186.py replays both faults on the recorded observation.

This plays the room from PHASES start offsets and requires, in every one,
no pos_stall/no_progress in room 201 and the hero out of it (or dead) by
FRAMES; a run that never reaches room 201 alive means the fixture moved.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_room201.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-stage-09-entry-wolfkin.pyboy"
ROOM = 201
FRAMES = 5200        # entry at ~2,170-2,550; the fixed pilot leaves by ~4,150
PHASES = (0, 1, 2, 3)  # frames ticked after the state loads


def play(phase: int) -> dict:
    """One run from the state, `phase` frames late. Returns its room-201 story."""
    out = ROOT / "tmp/pilot-room201"
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                kind="entry", name=f"wolfkin-s9-entry-p{phase}",
                run_seed=None, frames=FRAMES, shot_every=FRAMES, out=str(out))
    from pyboy import PyBoy
    load = PyBoy.load_state

    def late_load(pb, f):
        load(pb, f)
        for _ in range(phase):
            pb.tick()
    PyBoy.load_state = late_load
    try:
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        PyBoy.load_state = load
    story = dict(phase=phase, entered=None, left=None, died=None, stalls=[],
                 died_before=None,
                 error=next((e["detail"] for e in events if e["kind"] == "task_error"), None))
    for e in events:
        if e["kind"] == "room":
            new = e["detail"].split("->")[1]
            if new.startswith(f"({ROOM},") and story["entered"] is None:
                story["entered"] = e["frame"]
            elif (story["entered"] is not None and story["left"] is None
                  and story["died"] is None and not new.startswith(f"({ROOM},")):
                story["left"] = e["frame"]
        elif (e["kind"] == "death" and story["entered"] is not None
              and story["left"] is None and story["died"] is None):
            story["died"] = e["frame"]
        elif (e["kind"] == "death" and story["entered"] is None
              and story["died_before"] is None):
            story["died_before"] = e["frame"]
        elif e["kind"] in ("pos_stall", "no_progress") and f"({ROOM}," in e["detail"]:
            story["stalls"].append(e)
    return story


def main() -> int:
    ok = True
    for phase in PHASES:
        st = play(phase)
        e, l, d = st["entered"], st["left"], st["died"]
        print(f"phase +{phase}: room {ROOM} entered {e}, left {l}, died {d},"
              f" stalls {len(st['stalls'])}")
        if st["error"]:
            print(f"FAIL task error: {st['error']}")
            return 1
        if e is None:
            print(f"FAIL the route never reached room {ROOM}"
                  f" (died at {st['died_before']}): the fixture moved")
            return 1
        if st["stalls"]:
            print(f"FAIL stall reported in room {ROOM}: {st['stalls'][0]}")
            ok = False
        if l is None and d is None:
            print(f"FAIL the pilot was still in room {ROOM}, alive, at frame {FRAMES}")
            ok = False
    print("[pilot-room201] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
