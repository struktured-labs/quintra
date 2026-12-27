#!/usr/bin/env python3
"""The pilot walks out of a marked Hydra bite, and not onto a burning floor.

Two faults that made the Blood Hydra (stage 8) look harder than he is, found
in the #1823 fights:

  - controller_action drops a direction pressed again within the cartridge's
    tap window when the dash would end in a head's marked strike (#1659). A
    hero already inside the mark lost the press that walks out of it, for up
    to 25 frames at a time: 83 of 106 bites hit a hero who had stood in the
    mark for 30 frames or more.
  - Aim taps, kiting and dodges press raw directions and did not look at
    boss_floor patches: 102 of 112 floor hits were a step onto a patch that
    was already burning.

Pure Python, no ROM: controller_action runs with its planner replaced by a
fixed press, so only its last filters are under test.

usage: PYTHONPATH=scripts uv run --with pyboy python scripts/test_pilot_strike_exit.py
"""
import run_pyboy_checkpoints as rp
from quintra_pyboy_env import ROOM_H, ROOM_W
from run_pyboy_checkpoints import (ACTION_A, ACTION_DOWN, ACTION_LEFT,
                                   ACTION_RIGHT, ACTION_UP)

FLOOR, WALL = 1, 2
# A strike column as observe() marks it: 22 px wide, in hero-centre space.
MARK = {"kind": "hydra_head", "x0": 80, "y0": 60, "x1": 102, "y1": 100, "delay": 0}
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def scene(cx: int, cy: int, frame: int, hazards=(), patches=(), hero: int = 1) -> dict:
    """A bare room with the hero's centre (x + 8, y + 12) at (cx, cy)."""
    tiles = [WALL if tx in (0, ROOM_W - 1) or ty in (0, ROOM_H - 1) else FLOOR
             for ty in range(ROOM_H) for tx in range(ROOM_W)]
    return {"tiles": tiles, "x": cx - 8, "y": cy - 12, "class_id": hero,
            "hp": 12, "hp_max": 12, "mp": 0, "room": 0, "facing": 1,
            "loop_counter": 1000 + frame, "hostiles": [], "projectiles": [],
            "pickups": [], "hazards": list(hazards), "floor_patches": list(patches)}


def press(wants: list[int], cx: int, cy: int, **room) -> list[int]:
    """The pads that come out when the planner asks for `wants`, a frame each."""
    planner = rp._pilot_action
    rp._taps.update(last_pad=0, press_at={}, aim=0, aim_held=0)
    rp._dash["seq"] = []
    out = []
    try:
        for frame, want in enumerate(wants, 1):
            rp._pilot_action = lambda _obs, _elapsed, want=want: want
            out.append(rp.controller_action(scene(cx, cy, frame, **room), frame) & 0x0F)
    finally:
        rp._pilot_action = planner
    return out


def main() -> int:
    # RIGHT, two frames of nothing, then RIGHT held: a press inside the tap window.
    again = [ACTION_RIGHT, 0, 0] + [ACTION_RIGHT] * 10
    out = press(again, 85, 80, hazards=[MARK])
    check(out[3:] == [ACTION_RIGHT] * 10,
          f"inside the mark, the press that walks out goes through ({out[3:]})")
    # #1659 stays: beside the mark, the same press would dash back under it.
    out = press(again, 70, 80, hazards=[MARK])
    check(out[3] == 0, "beside the mark, a second tap toward it is still dropped")
    out = press([ACTION_LEFT, 0, 0, ACTION_LEFT], 70, 80, hazards=[MARK])
    check(out[3] == ACTION_LEFT, "beside the mark, a second tap away from it is kept")

    # A 3x2 pool at tiles 10..12 x 6..7: px 80..103 x 48..63.
    pool = [(10, 6, 3, 2, 1)]
    for name, want, cx, cy in (("right", ACTION_RIGHT, 78, 56), ("left", ACTION_LEFT, 105, 56),
                               ("down", ACTION_DOWN, 92, 46), ("up", ACTION_UP, 92, 65)):
        check(press([want], cx, cy, patches=pool) == [0],
              f"beside a pool, a step {name} onto it is dropped")
        check(press([want], cx, cy) == [want], f"with no pool, the step {name} is kept")
    check(press([ACTION_RIGHT | ACTION_UP], 78, 56, patches=pool) == [ACTION_UP],
          "a diagonal keeps the half that stays off the pool")
    check(press([ACTION_LEFT], 78, 56, patches=pool) == [ACTION_LEFT],
          "a step away from the pool is kept")
    # Wolfkin's stab lunges about 14 px; another hero's aim tap does not.
    stab = [ACTION_RIGHT | ACTION_A]
    check(press(stab, 68, 56, patches=pool, hero=0) == [0],
          "Wolfkin does not stab his way onto a pool 12 px ahead")
    check(press(stab, 68, 56, patches=pool, hero=1) == [ACTION_RIGHT],
          "another hero may still aim at it from there")
    # On a pool the escape steers: the guard must not hold the hero there.
    out = press([0], 82, 56, patches=pool)
    check(out == [ACTION_LEFT], f"on a pool's edge, the pilot steps off it ({out})")

    if FAILS:
        print(f"[pilot-strike-exit] FAIL {len(FAILS)}: {FAILS[0]}")
        return 1
    print("[pilot-strike-exit] PASS the pilot leaves a marked bite and keeps off burning floor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
