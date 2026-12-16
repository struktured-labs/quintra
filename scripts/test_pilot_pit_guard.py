#!/usr/bin/env python3
"""#1152: the pilot never walks its feet centre onto a trap pit.

Routes keep a pose's four foot corners off pits (pose_open), but an evade,
unstick or attack step does not pass through pose_open, and a pit is a fall
from any HP. On one hazard-stack build (#1397) the stage-6 Vespine entry
pilot walked down onto room 125's pit beside a Void Bat at full hearts, so
test_pilot_fading_floor's live arm never reached a fading floor.
pit_guard, applied after rune_guard, works like it:

  1. a step whose feet centre ((x+8)>>3, (y+12)>>3) would reach a pit within
     PIT_LOOKAHEAD px becomes the first perpendicular step that keeps off
     every pit, or no step; A and B are kept;
  2. a step that keeps clear, a pose already over a pit, and the Riftwild
     (whose bank-1 slot 5 is atlas art, not a pit) are left alone.

The live proof is test_pilot_fading_floor's Vespine arm (room 124 plates).

    uv run python scripts/test_pilot_pit_guard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402

FAILS: list[str] = []
W, H = pilot.ROOM_W, pilot.ROOM_H
PIT = (9, 10)                       # one pit cell mid-room


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def obs_at(x: int, y: int, pits=(PIT,), world: bool = False) -> dict:
    tiles = [1] * (W * H)
    for cx, cy in pits:
        tiles[cy * W + cx] = pilot.BGT_PIT
    return {"x": x, "y": y, "tiles": tiles, "world_mode": world}


def above(cell: tuple, gap: int = 1) -> tuple:
    """A pose whose feet centre is `gap` px above `cell`."""
    return cell[0] * 8 - 8 + 4, cell[1] * 8 - 12 - gap


def main() -> int:
    A, B = pilot.ACTION_A, pilot.ACTION_B
    DOWN, UP = pilot.ACTION_DOWN, pilot.ACTION_UP
    LEFT, RIGHT = pilot.ACTION_LEFT, pilot.ACTION_RIGHT
    g = pilot.pit_guard
    pilot._move["walkable"] = pilot.WALKABLE

    print("[pit-guard] steps into a pit turn aside or stop")
    o = obs_at(*above(PIT, 1))
    out = g(o, DOWN | A)
    check(out & 0x0F in (LEFT, RIGHT) and out & A,
          f"1 px above the pit, DOWN+A becomes a sidestep with A ({out:#x})")
    o = obs_at(*above(PIT, pilot.PIT_LOOKAHEAD))
    check(g(o, DOWN) & 0x0F != DOWN,
          f"{pilot.PIT_LOOKAHEAD} px above it, DOWN is still turned")
    # A pit on both sides of the column: no sidestep keeps clear.
    walled = obs_at(*above(PIT, 1), pits=(PIT, (8, 9), (10, 9), (8, 10), (10, 10)))
    out = g(walled, DOWN | B)
    check(out == B, f"pits on every side: no step, B kept ({out:#x})")

    print("[pit-guard] everything else is left alone")
    o = obs_at(*above(PIT, pilot.PIT_LOOKAHEAD + 1))
    check(g(o, DOWN) == DOWN,
          f"{pilot.PIT_LOOKAHEAD + 1} px above it, DOWN is untouched")
    o = obs_at(*above(PIT, 1))
    check(g(o, UP) == UP and g(o, A) == A,
          "a step away from it, and a press with no step, are untouched")
    on = (PIT[0] * 8 - 8, PIT[1] * 8 - 12)
    o = obs_at(*on)
    check(g(o, DOWN) == DOWN, "already over the pit, the step is left alone")
    o = obs_at(*above(PIT, 1), world=True)
    check(g(o, DOWN) == DOWN, "the Riftwild's tile 5 is not a pit")

    if FAILS:
        print(f"[pit-guard] FAIL ({len(FAILS)})")
        return 1
    print("[pit-guard] PASS a step into a trap pit turns aside or stops, "
          "keeping A/B; clear steps, a pose over a pit and the Riftwild are untouched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
