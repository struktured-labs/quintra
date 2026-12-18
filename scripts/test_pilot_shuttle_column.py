#!/usr/bin/env python3
"""The PyBoy pilot gets past a target behind a crystal column (#1027).

Seed 0x5EED1234, Corvin, from the stage-4 Riftwild state: the route reaches
stage-5 room 87, whose last two hostiles include one in a pocket behind a
crystal column. Its only firing poses lie inside Corvin's retreat radius, so
the pilot shuttled 1-3 px across the radius line for the rest of the run
(2,000+ frames; qa_sweep's old exact-pose pos_stall never tripped). The #975
breaker fired, but its 40-frame perpendicular nudge resumed the shuttle.

Now break_dither also trips on net displacement over a window and detours
along the BFS route to a firing pose before handing back, and qa_sweep's
pos_stall measures net displacement too, so a shuttle reports a stall.

The fight itself depends on frame phase: started 0-5 frames apart, main
(660101a7) leaves room 87 after 1,991 to 2,981 frames, or the hero dies
there; a ROM whose stage-state build differs by one frame (#1040) dies. So
this plays the task from PHASES start offsets and requires, in every one,
no pos_stall/no_progress in room 87 and no hero still alive in it when the
run ends (that is the shuttle), and in at least MIN_CLEARS of them a clear
that leaves the room. A phase whose hero dies on the way, before room 87,
counts as no clear; a route that misses room 87 alive means the fixture moved.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_shuttle_column.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402

SEED = 0x5EED1234
STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-04-corvin.pyboy"
ROOM = 87
# Entry is at ~1,750-2,800 and a clear takes up to ~3,450 frames in the
# room (#1550: phase +0 entered at 2,757 and left at 6,186, no stall), so a
# late entry needs more than 6,000. A run stops once room 87 is decided, so
# only a pilot still in the room pays for it; the old one never left.
FRAMES = 7200
PHASES = (0, 1, 2, 3)  # frames ticked after the state loads
MIN_CLEARS = 2
_NOI = (ROOT / "rom/working/quintra.noi").read_text()
PLAYER, RUN_STATE = (int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", _NOI).group(1), 16)
                     for n in ("_player", "_run_state"))         # main 660101a7 clears at offsets 0-4, not 5


def play(phase: int) -> dict:
    """One run from the state, `phase` frames late. Returns its room-87 story."""
    out = ROOT / "tmp/pilot-shuttle-column"
    # The story is decided once the hero leaves room 87 or dies in it, so
    # stop there. Played on to FRAMES, a run that cleared early wandered
    # into the next rooms (a Prism Toggle room's pilot planning took most
    # of the test's time) and could pass CI's 600 s cap (#1403).
    seen = dict(entered=False)

    def decided(e):
        if e["kind"] == "room":
            inside = e["detail"].split("->")[1].startswith(f"({ROOM},")
            if inside:
                seen["entered"] = True
            return seen["entered"] and not inside
        return e["kind"] == "death" and seen["entered"]
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                kind="riftwild", name=f"corvin-s4r-5eed1234-p{phase}",
                run_seed=SEED, frames=FRAMES, shot_every=FRAMES, out=str(out),
                stop=decided)
    from pyboy import PyBoy
    load = PyBoy.load_state

    def late_load(pb, f):
        load(pb, f)
        for _ in range(phase):
            pb.tick()
    # #1293: the route to room 87 is chaos. A one-frame shift in the
    # stage-state build had the hero die in room 86 from 7 of 10 offsets,
    # though every offset that arrived cleared the column without a stall.
    # Keep the hero alive until it reaches room 87, so only the subject
    # (the column shuttle) is judged; inside room 87 deaths count as before.
    tick = PyBoy.tick

    def guarded_tick(pb, *a, **k):
        r = tick(pb, *a, **k)
        m = pb.memory
        if m[RUN_STATE + 1] != ROOM and m[PLAYER + 2]:
            m[PLAYER + 2] = m[PLAYER + 1]
        return r
    PyBoy.load_state = late_load
    PyBoy.tick = guarded_tick
    try:
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        PyBoy.load_state = load
        PyBoy.tick = tick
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
    ok, clears = True, 0
    for phase in PHASES:
        st = play(phase)
        e, l, d = st["entered"], st["left"], st["died"]
        print(f"phase +{phase}: room {ROOM} entered {e}, left {l}, died {d},"
              f" stalls {len(st['stalls'])}")
        if st["error"]:
            print(f"FAIL task error: {st['error']}")
            return 1
        if e is None and st["died_before"] is not None:
            # The same frame-phase chaos as a death in the room, one room
            # earlier: the route fights through room 86 first (1 phase in 8
            # died there on the max-Will Phase 1 ROM, 0 in 8 on main).
            print(f"  (the hero died on the way, frame {st['died_before']})")
            continue
        if e is None:
            print(f"FAIL the route never reached room {ROOM}: the fixture moved")
            return 1
        if st["stalls"]:
            print(f"FAIL stall reported in room {ROOM}: {st['stalls'][0]}")
            ok = False
        if l is None and d is None:
            print(f"FAIL the pilot was still in room {ROOM}, alive, at frame {FRAMES}")
            ok = False
        clears += l is not None
    if clears < MIN_CLEARS:
        print(f"FAIL only {clears} of {len(PHASES)} phases cleared room {ROOM}")
        ok = False
    print("[pilot-shuttle-column] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
