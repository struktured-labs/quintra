#!/usr/bin/env python3
"""The PyBoy pilot clears stage-9 room 201 without a left/right dither (#1186).

Normal Wolfkin from the stage-9 entry state (the qa_sweep task
normal-wolfkin-s9-entry) reaches room 201, whose Fold Stars stack at about
(88,168) under a floor ledge. The pilot stood at (112,152) pressing LEFT and
RIGHT with no swing: the route to a firing pose cut through the 24 px retreat
radius, so each step turned round, and stacked stars kept restarting the
dither watch (qa_sweep pos_stall at 4,235 and 4,836; it left at 5,564).
test_pilot_dither_1186.py replays both faults on the recorded observation.

This plays start offsets from SCAN, cutting short a run whose route leaves
for a room off the way to 201, until PLAY of them reach room 201, and
requires, in every one, no pos_stall/no_progress there and the hero out of it
(or dead) within ROOM_BUDGET frames of entering. The route to it depends on frame phase (a draw-only ROM
change sent two phases out of room 192 by another door), so a phase that
never enters room 201 is skipped; fewer than MIN_REACH entering it means the
fixture moved.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_room201.py
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-stage-09-entry-wolfkin.pyboy"
ROOM = 201
FRAMES = 7200        # a run's cap; it stops early once the pilot leaves 201
ROOM_BUDGET = 3600   # frames the pilot may spend in room 201 from entering it:
                     # ~1,600-1,900 before #1268's stage-9 HP curve, up to
                     # 2,978 after it. A phase that enters later than
                     # FRAMES - ROOM_BUDGET is not judged (the scan goes on).
JOBS = int(os.environ.get("QUINTRA_ROOM201_JOBS", "4"))  # PyBoys at once
SCAN = range(40)       # start phases (frames ticked after the state loads)
PLAY = 2               # phases that reach room 201 and are played out (the
                       # suite caps a test at 600 s: ~47k frames on CI here)
ROUTE = {191, 192, 202, 201}  # rooms on the way: a run that enters any other
                              # before room 201 is cut short (it cannot count)
MIN_REACH = 2          # #1243: a timing-only ROM change sent phases 0-1 out of
                       # room 192 by another door (to 193), never via 201.
                       # #1268's stage-9 HP curve sent all of 0-3 that way,
                       # and #1318's pilot moved the next set: the route is
                       # phase-chaotic, so the phases are found, not pinned.


def off_route(e: dict, seen: list, task: dict) -> bool:
    """qa_sweep stop hook: True once the run leaves the route before room 201,
    or leaves room 201 (its story is then complete). Entering room 201 in
    time lifts the run's cap from FRAMES - ROOM_BUDGET to FRAMES."""
    if e["kind"] != "room":
        return False
    new = int(e["detail"].split("->")[1].split(",")[0].strip("( "))
    if new == ROOM:
        if not seen and e["frame"] <= FRAMES - ROOM_BUDGET:
            task["frames"] = FRAMES
        seen.append(new)
        return False
    return bool(seen) or new not in ROUTE


def play(phase: int) -> dict:
    """One run from the state, `phase` frames late. Returns its room-201 story;
    a run off the route to room 201 stops early with entered None."""
    out = ROOT / "tmp/pilot-room201"
    seen: list = []
    # A run that has not entered room 201 by FRAMES - ROOM_BUDGET is never
    # judged, so it stops there: qa_sweep re-reads task["frames"] every
    # frame, and off_route lifts it to FRAMES on a timely entry. Without the
    # early cap a phase that wanders on the route plays all FRAMES, and a
    # timing-only ROM change that needs more phases ran past the suite's
    # 600 s cap on CI (#1298: 19 phases tried against main's 13).
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                kind="entry", name=f"wolfkin-s9-entry-p{phase}",
                run_seed=None, frames=FRAMES - ROOM_BUDGET + 1, shot_every=FRAMES,
                out=str(out))
    task["stop"] = lambda e: off_route(e, seen, task)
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
    ok, reached = True, 0
    tried = 0
    # Phases play JOBS at a time, but are judged in SCAN order and the scan
    # stops at the same phase as a serial one: a wave's later phases past the
    # PLAY-th entry are discarded unread. A wave cuts the wall time of a
    # timing-only ROM change that needs more phases (#1298 tried 19).
    phases = list(SCAN)
    with ProcessPoolExecutor(max_workers=JOBS) as pool:
        stories = []
        for i in range(0, len(phases), JOBS):
            stories += pool.map(play, phases[i:i + JOBS])
            if sum(1 for st in stories if st["entered"] is not None
                   and st["entered"] <= FRAMES - ROOM_BUDGET) >= PLAY:
                break
    for st in stories:
        if reached == PLAY:
            break
        tried += 1
        phase = st["phase"]
        e, l, d = st["entered"], st["left"], st["died"]
        print(f"phase +{phase}: room {ROOM} entered {e}, left {l}, died {d},"
              f" stalls {len(st['stalls'])}")
        if st["error"]:
            print(f"FAIL task error: {st['error']}")
            return 1
        if e is None or e > FRAMES - ROOM_BUDGET:
            continue
        reached += 1
        if st["stalls"]:
            print(f"FAIL stall reported in room {ROOM}: {st['stalls'][0]}")
            ok = False
        if d is None and (l is None or l - e > ROOM_BUDGET):
            print(f"FAIL the pilot was still in room {ROOM}, alive, {ROOM_BUDGET} "
                  "frames after entering it")
            ok = False
    print(f"{reached} of {tried} phases entered room {ROOM}")
    if reached < MIN_REACH:
        print(f"FAIL only {reached} of phases {SCAN.start}-{SCAN.stop - 1} entered "
              f"room {ROOM}: the fixture moved")
        ok = False
    print("[pilot-room201] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
