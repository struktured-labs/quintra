#!/usr/bin/env python3
"""The PyBoy pilot clears stage-9 room 201 without a left/right dither (#1186).

Normal Wolfkin from the stage-9 entry state (the qa_sweep task
normal-wolfkin-s9-entry) reaches room 201, whose Fold Stars stack at about
(88,168) under a floor ledge. The pilot stood at (112,152) pressing LEFT and
RIGHT with no swing: the route to a firing pose cut through the 24 px retreat
radius, so each step turned round, and stacked stars kept restarting the
dither watch (qa_sweep pos_stall at 4,235 and 4,836; it left at 5,564).
test_pilot_dither_1186.py replays both faults on the recorded observation.

The pilot first plays the stage-9 entry state once to the door of room 202,
the room before 201, and that frame is saved (#1298). The scan plays start
offsets from SCAN from there, cutting short a run whose route leaves for a
room off the way to 201, until PLAY of them reach room 201, and requires, in
every one, no pos_stall/no_progress there and the hero out of it (or dead)
within ROOM_BUDGET frames of entering. The route to it depends on frame phase
(a draw-only ROM change sent two phases out of room 192 by another door), so
a phase that never enters room 201 is skipped; fewer than MIN_REACH entering
it, or no LEG_PHASES phase of the entry leg reaching room 202, means the
fixture moved.

Why from room 202: every phase walks the same entry leg (~1,500 frames) and
the choice of 201 or 203 is made on leaving 202. Scanned from stage entry,
#1298's timing needed 23 phases to find two that enter 201 (main 13) and the
scan ran past the suite's 600 s cap on CI; from 202, 8 of 24 phases enter it,
phases 0 and 1 among them, and a miss costs half the frames.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_room201.py
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-stage-09-entry-wolfkin.pyboy"
ROOM = 201
LEG = 202            # the entry leg ends at this room's door; the scan starts there
LEG_FRAMES = 3000    # the leg's cap (it reached 202 at ~1,500-1,750)
LEG_PHASES = range(12)  # start phases the entry leg tries, in order. Six
                       # were not enough on #1454's merge with main 463076111:
                       # phases 0-5 all left room 192 by another door, phase 6
                       # reached 202 at once and the 201 scan passed. The leg
                       # stops at the first phase that gets there, so a wider
                       # range costs nothing while an early phase works.
FRAMES = 6000        # a run's cap from the room-202 state; it stops early once
                     # the pilot leaves 201 (phases enter 201 at ~1,300-1,600)
ROOM_BUDGET = 4200   # frames the pilot may spend in room 201 from entering it:
                     # ~1,600-1,900 before #1268's stage-9 HP curve, up to
                     # 2,978 after it. On the hazard stack (#1398) phase 1
                     # took 3,995 with no stall: a 46 HP Bubble, a Hue Mimic
                     # and Fold Stars rising from two to five, enemy HP
                     # falling in every 120-frame sample, the room clear at
                     # 3,764 in. The dither this guards (#1186) shows as
                     # pos_stall, which is still checked. A phase that enters
                     # later than FRAMES - ROOM_BUDGET is not judged.
SCAN = range(40)       # start phases (frames ticked after the state loads)
PLAY = 2               # phases that reach room 201 and are played out (the
                       # suite gives this test 1200 s, pyboy_suite.txt: since
                       # #1495 the pilot dodges room 202's thorn bloom and
                       # fault line, and most phases leave it for 203)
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


def leg_start(phase: int, out: Path) -> Path:
    """The stage-9 entry state `phase` frames late, beside a manifest so
    quintra_pyboy_env still pins the ROM and PyBoy."""
    from pyboy import PyBoy
    pb = PyBoy(str(ROOT / "rom/working/quintra.gbc"), window="null",
               sound_emulated=False)
    with open(STATE, "rb") as f:
        pb.load_state(f)
    for _ in range(phase):
        pb.tick()
    f = io.BytesIO()
    pb.save_state(f)
    pb.stop(save=False)
    state = out / f"stage-09-entry-wolfkin-p{phase}.pyboy"
    state.write_bytes(f.getvalue())
    manifest = json.loads((STATE.parent / "manifest.json").read_text())
    record = dict(next(r for r in manifest["states"] if r["file"] == STATE.name))
    record.update(file=state.name, sha256=hashlib.sha256(f.getvalue()).hexdigest())
    manifest["states"] = [record]
    (out / "manifest.json").write_text(json.dumps(manifest))
    return state


def entry_leg() -> Path | None:
    """Play the stage-9 entry state to room 202's door, from the first start
    phase in LEG_PHASES that gets there; save that frame beside a manifest so
    quintra_pyboy_env still pins the ROM and PyBoy. None when no phase
    reaches room 202 (the fixture moved). The leg is as phase-chaotic as the
    rest of the route: on main 420803a3 phases 2 and 5 leave room 192 by
    another door, and #1166's timing-only cuts moved phase 0 there (a
    pass-keyed replay of main's input matched until a frame-clocked timer,
    the weapon surge, ran out on another pass)."""
    from pyboy import PyBoy
    out = tmp_path("pilot-room201-leg")
    out.mkdir(parents=True, exist_ok=True)
    for phase in LEG_PHASES:
        grabbed: list = []
        stop = PyBoy.stop

        def grab(pb, *a, **k):
            # run_task stops a probe emulator first; the last stop is the run's.
            f = io.BytesIO()
            pb.save_state(f)
            grabbed.append(f.getvalue())
            return stop(pb, *a, **k)
        start = STATE if phase == 0 else leg_start(phase, out)
        task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(start),
                    kind="entry", name=f"wolfkin-s9-entry-leg-p{phase}",
                    run_seed=None, frames=LEG_FRAMES, shot_every=LEG_FRAMES,
                    out=str(ROOT / "tmp/pilot-room201"),
                    stop=lambda e: new_room(e) == LEG)
        PyBoy.stop = grab
        try:
            events = qa_sweep.run_task(task).get("events", [])
        finally:
            PyBoy.stop = stop
        rooms = [new_room(e) for e in events if new_room(e) is not None]
        print(f"entry leg, phase {phase}: rooms {rooms}")
        if rooms and rooms[-1] == LEG and grabbed:
            break
    else:
        return None
    state = out / "stage-09-room-202-wolfkin.pyboy"
    state.write_bytes(grabbed[-1])
    manifest = json.loads((STATE.parent / "manifest.json").read_text())
    record = dict(next(r for r in manifest["states"] if r["file"] == STATE.name))
    record.pop("room_counter", None)     # the entry room; this is room 202
    record.update(file=state.name, sha256=hashlib.sha256(grabbed[-1]).hexdigest())
    manifest["states"] = [record]
    (out / "manifest.json").write_text(json.dumps(manifest))
    return state


def play(phase: int, start: Path) -> dict:
    """One run from `start`, `phase` frames late. Returns its room-201 story;
    a run off the route to room 201 stops early with entered None, and one
    that has not entered room 201 by FRAMES - ROOM_BUDGET (never judged)
    stops there: qa_sweep re-reads task["frames"] every frame."""
    out = ROOT / "tmp/pilot-room201"
    seen: list = []
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(start),
                kind="entry", name=f"wolfkin-s9-room202-p{phase}",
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
    start = entry_leg()
    if start is None:
        print(f"FAIL the entry leg never reached room {LEG}: the fixture moved")
        print("[pilot-room201] FAIL")
        return 1
    ok, reached = True, 0
    tried = 0
    for phase in SCAN:
        if reached == PLAY:
            break
        tried += 1
        st = play(phase, start)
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
