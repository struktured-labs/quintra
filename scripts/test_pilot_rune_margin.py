#!/usr/bin/env python3
"""The pilot's Rune route keeps out of rune_guard's margin (#1537).

In stage-2 court room 23 (Corvin and Picsean, seed 1, after #1532) the pilot
shuttled 2 px on one spot for 3,000+ frames: with the pitch-0 plate lit,
rune_beat routed to the next note (16, 12) through cell (14, 4), beside the
pitch-3 trap (15, 4). rune_guard refuses a step whose RUNE_LOOKAHEAD px reach
a trap's contact cell, so it turned RIGHT into DOWN or UP every beat, and the
route asked for (14, 4) again every beat. rune_beat now routes round the
guard's margin (rune_guard_margin), falling back to the old route if the
margin closes every path.

Checks, with no ROM: the stall's own geometry (room 23's visible tiles, its
plates and lit mask, the hero at (109, 24)) driven through puzzle_action ->
rune_guard with a 1 px a frame, zero-lag pad model, from that pose and from
every pose along the row:
  - the margin is the cells left of and above a trap (the cart's rounding);
    a goal inside a margin is still routed to; with nothing lit there is no
    trap and so no margin;
  - the hero reaches the next plate's contact cell within the frame budget
    and never touches a trap's contact cell;
  - when the margin closes every path, the old route is the fallback;
  - CONTROL: with the margin emptied (the old route) the stall pose never
    arrives, so the check is not vacuous. The zero-lag model reproduces
    the stall in a stylised form: with input lag the old route sometimes
    slips through here, which is why only some soak trajectories stalled.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as rpc  # noqa: E402

# Room 23's visible 20x17 tiles at the stall (stage 2, main 28beb8d36).
ROWS = [
    [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
    [2, 1, 1, 1, 1, 1, 20, 20, 20, 1, 1, 20, 21, 21, 1, 1, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 20, 20, 20, 20, 1, 1, 1, 21, 21, 23, 23, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [2, 1, 1, 1, 116, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 114, 1, 1, 20, 1],
    [2, 20, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 20, 1],
    [2, 20, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 20, 20, 1, 1, 1, 1],
    [2, 20, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 20, 20, 20, 20, 1, 1, 1, 1],
    [3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 1, 1, 1, 20, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 20, 1],
    [2, 1, 1, 113, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 112, 1, 20, 1],
    [2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 20, 20, 20, 1, 1, 1, 1, 1, 1, 20, 20, 1, 1, 1, 1],
    [2, 1, 1, 1, 20, 20, 20, 1, 1, 1, 1, 1, 1, 20, 20, 20, 1, 1, 1, 1],
    [2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 21],
]
TILES = [t for row in ROWS for t in row]
# (x, y, pitch) per plate; bit 2 (pitch 0, at (4, 4)) is lit.
PUZZLE = {"kind": pp.PUZZLE_RUNE, "locked": 1,
          "runes": [(3, 12, 2), (16, 12, 1), (4, 4, 0), (15, 4, 3)], "rune_lit": 4}
GOAL = (16, 12)
TRAPS = {(3, 12), (15, 4)}
BUDGET = 400
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def obs_at(x: int, y: int) -> dict:
    return {"x": x, "y": y, "tiles": TILES, "room": 23, "world_screen": 8,
            "world_mode": 0, "class_id": 2, "hostiles": [], "projectiles": [],
            "pickups": [], "hazards": [], "puzzle": dict(PUZZLE), "hp": 4,
            "hp_max": 14, "iframes": 0}


def drive(x: int, y: int) -> tuple[bool, set, int]:
    """Pad model: 1 px a frame along each held axis, refused into a closed
    pose. Returns (arrived, trap cells touched, distinct poses visited)."""
    pp._state.clear()
    touched, seen = set(), set()
    for f in range(BUDGET):
        o = obs_at(x, y)
        rpc._move["walkable"] = rpc.move_walkable(o, set())
        cell = rpc._rune_cell(x, y)
        if cell in TRAPS:
            touched.add(cell)
        if cell == GOAL:
            return True, touched, len(seen)
        seen.add((x, y))
        a = pp.puzzle_action(o, f)
        if a is None:
            return False, touched, len(seen)
        a = rpc.rune_guard(o, a)
        dx, dy = rpc.pad_delta(a & 0x0F)
        if rpc.pose_open(o, x + dx, y + dy):    # the pilot's pads are single-axis
            x, y = x + dx, y + dy
    return False, touched, len(seen)


def main() -> int:
    print("[pilot-rune-margin] units")
    margin = pp.rune_guard_margin({(15, 4)}, rpc.RUNE_LOOKAHEAD)
    check(margin == {(14, 4), (15, 3)},
          f"the margin is the cells left of and above a trap ({sorted(margin)})")
    pp._state.clear()
    dark = obs_at(60, 24)
    dark["puzzle"]["rune_lit"] = 0
    ends = {(4, 4), (15, 4)}                  # pitch 0 and pitch 3
    check(not ends & pp.rune_trap_cells(dark),
          "with nothing lit both scale ends may open the phrase: no margin on them")
    # A goal left of a trap sits in its margin; it must stay routable.
    pp._state.clear()
    near = obs_at(60, 88)
    near["puzzle"] = {"kind": pp.PUZZLE_RUNE, "locked": 1, "rune_lit": 1,
                      "runes": [(4, 4, 0), (9, 12, 1), (10, 12, 2)]}
    rpc._move["walkable"] = rpc.move_walkable(near, set())
    check((9, 12) in pp.rune_guard_margin({(10, 12)}, rpc.RUNE_LOOKAHEAD)
          and pp.puzzle_action(near, 0) not in (None, 0),
          "a next plate inside a trap's margin is still routed to")
    # Fallback: a margin that closes every path leaves the old route.
    pp._state.clear()
    stall = obs_at(109, 24)
    rpc._move["walkable"] = rpc.move_walkable(stall, set())
    real = pp.rune_guard_margin
    pp.rune_guard_margin = lambda traps, look: {(c, r) for c in range(20) for r in range(17)}
    try:
        step = pp.puzzle_action(stall, 0)
    finally:
        pp.rune_guard_margin = real
    check(step not in (None, 0),
          f"when the margin closes every path the old route still steps ({step})")
    starts = [(x, 24) for x in range(60, 110, 7)]      # 60 .. 109, the stall pose
    for sx, sy in starts:
        arrived, touched, _ = drive(sx, sy)
        check(arrived and not touched,
              f"from ({sx}, {sy}) the hero lights {GOAL} without touching a trap"
              f" (arrived {arrived}, traps {sorted(touched)})")
    real = pp.rune_guard_margin
    pp.rune_guard_margin = lambda traps, look: set()
    try:
        arrived, _, poses = drive(109, 24)
    finally:
        pp.rune_guard_margin = real
    check(not arrived,
          f"CONTROL: the old route never arrives from the stall pose ({poses} poses)")
    print(f"[pilot-rune-margin] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
