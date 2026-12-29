#!/usr/bin/env python3
"""The PyBoy pilot clears stage-9 room 201 without a left/right dither (#1186).

Normal Wolfkin from the stage-9 entry state (the qa_sweep task
normal-wolfkin-s9-entry) reaches room 201, whose Fold Stars stack at about
(88,168) under a floor ledge. The pilot stood at (112,152) pressing LEFT and
RIGHT with no swing: the route to a firing pose cut through the 24 px retreat
radius, so each step turned round, and stacked stars kept restarting the
dither watch (qa_sweep pos_stall at 4,235 and 4,836; it left at 5,564).
test_pilot_dither_1186.py replays both faults on the recorded observation.

Room 201 has two ways in from the entry: through 202, or through 192. Which
door the pilot takes depends on frame phase, and any ROM change moves it, so
the scan plays start offsets from SCAN from the stage-9 entry state, cutting
short a run whose route leaves for a room off both ways, until PLAY of them
reach room 201. It requires, in every one, no pos_stall/no_progress there and
the hero out of it (or dead) within ROOM_BUDGET frames of entering. A phase
that never enters room 201 is skipped; fewer than MIN_REACH entering it means
the fixture moved.

Until #1766 step 3 a leg through 202 was played first and the scan began
there. With the ordinary rooms' new bullets the pilot leaves the entry room
for 192 in 11 phases of 12 (main: 2 of 6), so 0 of 40 counted, though it
entered room 201 in 6 of those 12 (frames 4,644 to 5,192; main 2,694, 3,326).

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
ENTER = 5600         # a run's cap to enter room 201 from the stage entry
ROOM_BUDGET = 5400   # frames the pilot may spend in room 201 from entering it:
                     # ~1,600-1,900 before #1268's stage-9 HP curve, up to
                     # 2,978 after it. On the hazard stack (#1398) phase 1
                     # took 3,995 with no stall: a 46 HP Bubble, a Hue Mimic
                     # and Fold Stars rising from two to five, enemy HP
                     # falling in every 120-frame sample, the room clear at
                     # 3,764 in. The dither this guards (#1186) shows as
                     # pos_stall, which is still checked.
                     # 4,200 until #1693, whose pilot sees this room's
                     # pendulum and stays out of its swing. The same 17
                     # arrivals, three timings each, before and after it:
                     # median 2,785 -> 2,968 frames, slowest 3,717 -> 4,625,
                     # deaths 10 -> 1 of 51, no stall in either. Without the
                     # pendulum in its sight: 2,805 frames and 7 deaths.
                     # 5,400 since #2001 (the Golem's cells join the line
                     # cap; nothing changes outside the Golem but ~10 cycles
                     # a build, the same frames a pass to 0.003): phase +1
                     # took 5,079, fighting all the way (pictures every 300
                     # frames: pickups, HP up and down, the hero never
                     # still), no pos_stall or no_progress, then left. Main
                     # sent that phase elsewhere; with the loop 30 shifted,
                     # both carts pass at 4,800.
FRAMES = ENTER + ROOM_BUDGET
SCAN = range(40)       # start phases (frames ticked after the state loads)
PLAY = 2               # phases that reach room 201 and are played out (the
                       # suite gives this test 1200 s, pyboy_suite.txt)
ROUTE = {191, 192, 202, 201}  # rooms on the way: a run that enters any other
                              # before room 201 is cut short (it cannot count)
MIN_REACH = 2          # #1243: a timing-only ROM change sent phases 0-1 out of
                       # room 192 by another door (to 193), never via 201.
                       # #1268's stage-9 HP curve sent all of 0-3 that way,
                       # and #1318's pilot moved the next set: the route is
                       # phase-chaotic, so the phases are found, not pinned.


def new_room(e: dict) -> int | None:
    if e["kind"] != "room":
        return None
    return int(e["detail"].split("->")[1].split(",")[0].strip("( "))


def off_route(e: dict, seen: list, task: dict) -> bool:
    """qa_sweep stop hook: True once the run leaves the route before room 201,
    or leaves room 201 (its story is then complete). Entering room 201 in
    time lifts the run's cap from FRAMES - ROOM_BUDGET to FRAMES."""
    new = new_room(e)
    if new is None:
        return False
    if new == ROOM:
        if not seen and e["frame"] <= FRAMES - ROOM_BUDGET:
            task["frames"] = FRAMES
        seen.append(new)
        return False
    return bool(seen) or new not in ROUTE


def play(phase: int) -> dict:
    """One run from the stage-9 entry state, `phase` frames late. Returns its room-201 story;
    a run off the route to room 201 stops early with entered None, and one
    that has not entered room 201 by FRAMES - ROOM_BUDGET (never judged)
    stops there: qa_sweep re-reads task["frames"] every frame."""
    out = ROOT / "tmp/pilot-room201"
    seen: list = []
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                kind="entry", name=f"wolfkin-s9-entry-p{phase}",
                run_seed=None, frames=FRAMES - ROOM_BUDGET + 1,
                shot_every=FRAMES, out=str(out))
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
    for phase in SCAN:
        if reached == PLAY:
            break
        tried += 1
        st = play(phase)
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
