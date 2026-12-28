#!/usr/bin/env python3
"""#1178: the pilot keeps off dark Rune plates that are not the next note.

A locked Rune Sequence room with hostiles is the fight's business
(pilot_puzzles.puzzle_action returns None while threatened), and the fight's
movement crossed dark plates. Each wrong note resets the phrase and costs half
a heart (puzzle.c update_sequence): on seed 0xC0FFEE01 stage-2 room 21 the
pilot lit two plates, walked onto the fourth, and repeated that for 4,000+
frames until the hero died.

  1. rune_trap_cells: with nothing lit both scale ends are safe; once a phrase
     is under way only the next note (and lit plates) are; falling phrases too.
  2. rune_guard: a step onto a trap becomes a perpendicular step or none,
     keeps A/B, and leaves a step onto the next note alone.
  3. Live: Normal Sauran from the after-stage-1 Riftwild state, seed
     0xC0FFEE01, solves room 21 with no wrong note. Which rooms come before
     it turns on single frames, so up to STARTS starts may look for it.

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_pilot_rune_guard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402

FAILS: list[str] = []
# Room 21's plates on seed 0xC0FFEE01: (x, y, pitch), a rising phrase.
RUNES = [(3, 4, 0), (16, 4, 1), (4, 12, 2), (15, 12, 3)]
FLOOR = [1] * (pilot.ROOM_W * pilot.ROOM_H)
STARTS = 4             # the road there is a journey of its own: try again a little later
LIVE_FRAMES = 9000     # the road there took 5,075 on one build (#1820)
ROOM = 21


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def obs_at(x: int, y: int, lit: int, runes=RUNES, locked: int = 1) -> dict:
    return {"x": x, "y": y, "tiles": FLOOR, "world_mode": False,
            "puzzle": {"kind": pp.PUZZLE_RUNE, "runes": runes,
                       "rune_lit": lit, "locked": locked}}


def pose_on(cell: tuple) -> tuple:
    """A pose whose contact cell ((x+8)>>3, (y+12)>>3) is `cell`."""
    return cell[0] * 8 - 8, cell[1] * 8 - 12


def pose_above(cell: tuple) -> tuple:
    """One pixel above `cell`'s contact cell: the next step down enters it."""
    return cell[0] * 8 - 8, cell[1] * 8 - 13


def traps_units() -> None:
    print("[traps] rune_trap_cells")
    cells = [(x, y) for x, y, _ in RUNES]
    check(pp.rune_trap_cells(obs_at(0, 0, 0)) == {cells[1], cells[2]},
          "nothing lit: both scale ends are safe, the middle notes are traps")
    check(pp.rune_trap_cells(obs_at(0, 0, 0b0011)) == {cells[3]},
          "pitches 0 and 1 lit (rising): only pitch 3 is a trap")
    check(pp.rune_trap_cells(obs_at(0, 0, 0b1000)) == {cells[0], cells[1]},
          "pitch 3 lit (falling): pitch 2 is next, 0 and 1 are traps")
    check(pp.rune_trap_cells(obs_at(0, 0, 0b0011, locked=0)) == frozenset(),
          "a solved room has no traps")


def guard_units() -> None:
    print("[guard] rune_guard")
    above_trap = pose_above((15, 12))        # 1 px above pitch 3's plate
    o = obs_at(*above_trap, 0b0011)
    down = pilot.ACTION_DOWN | pilot.ACTION_A
    out = pilot.rune_guard(o, down)
    check(not out & pilot.ACTION_DOWN,
          f"a step down onto the dark pitch-3 plate is refused ({out:#04x})")
    check(bool(out & pilot.ACTION_A), "A is kept")
    above_next = pose_above((4, 12))         # 1 px above pitch 2, the next note
    o = obs_at(*above_next, 0b0011)
    check(pilot.rune_guard(o, pilot.ACTION_DOWN) == pilot.ACTION_DOWN,
          "CONTROL: the step onto the next note is left alone")
    o = obs_at(*pose_on((15, 12)), 0b0011)   # already standing on the trap
    check(pilot.rune_guard(o, pilot.ACTION_UP) == pilot.ACTION_UP,
          "stepping off a trap is left alone")


def live_room_21(delay: int) -> dict:
    """One run, `delay` frames after the saved start."""
    import qa_sweep
    from pyboy import PyBoy
    state = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-01-sauran.pyboy"
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(state),
                kind="riftwild", name="rune-guard-sauran-c0ffee01",
                run_seed=0xC0FFEE01, frames=LIVE_FRAMES, shot_every=LIVE_FRAMES,
                out=str(ROOT / "tmp/pilot-rune-guard"))
    seen = dict(entered=None, solved=None, wrong=0, lit=0, last=None)
    real = pilot.controller_action

    def spy(obs, frame):
        pz = obs.get("puzzle") or {}
        if obs.get("room") == ROOM and not obs.get("world_mode") \
                and pz.get("kind") == pp.PUZZLE_RUNE:
            if seen["entered"] is None:
                seen["entered"] = frame
            lit = pz.get("rune_lit", 0)
            # A lit phrase that drops to zero while the hero stays in the
            # room is a wrong plate. Walking back into the room after
            # leaving it reads 0 too: a revisit, not a lost phrase.
            if seen["last"] is not None and frame != seen["last"] + 1:
                seen["lit"] = 0
            seen["last"] = frame
            seen["wrong"] += lit == 0 and seen["lit"] != 0
            seen["lit"] = lit
            if not pz.get("locked") and seen["solved"] is None:
                seen["solved"] = frame
        return real(obs, frame)

    load = PyBoy.load_state

    def later(pb, f):
        r = load(pb, f)
        for _ in range(delay):
            pb.tick()
        return r

    pilot.controller_action, PyBoy.load_state = spy, later
    try:
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        pilot.controller_action, PyBoy.load_state = real, load
    errors = [e["detail"] for e in events if e["kind"] == "task_error"]
    print(f"  start +{delay}: entered {seen['entered']}, solved {seen['solved']}, "
          f"phrase lost {seen['wrong']} times")
    check(not errors, f"no task error ({errors[:1]})")
    check(seen["wrong"] == 0, "no lit phrase is lost to a wrong plate")
    return seen


def live() -> None:
    print(f"[live] Normal Sauran, seed 0xC0FFEE01, room {ROOM}")
    runs = []
    for n in range(STARTS):
        runs.append(live_room_21(n * 7))
        if runs[-1]["solved"] is not None:
            break
    check(any(r["entered"] is not None for r in runs),
          f"fixture: the route reaches room {ROOM} within {LIVE_FRAMES} frames, from {len(runs)} starts")
    # Reached, it is solved: a run that got there and did not is no bad road.
    check(all(r["solved"] is not None for r in runs if r["entered"] is not None),
          f"room {ROOM}'s phrase is solved whenever it is reached")


def main() -> int:
    traps_units()
    guard_units()
    live()
    print(f"[pilot-rune-guard] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
