#!/usr/bin/env python3
"""qa_sweep's in_wall detector reads pits and live magma as floor (#1440).

A stage 3-8 sweep on main 56bff12b9 raised six in_wall events: stage-8 room
165, stage-3 room 43 and stage-5 room 89, each a hero standing beside a pit.
Wrapping run_pyboy_checkpoints.pose_open showed only floor (1, 19, 20) and
pit (5) under the probes. The cart judges a fall (and magma's burn) by the
feet tile alone, so a hero with a box corner over a pit's edge is alive and
free to move. pose_open still says no, so the pilot keeps routing round
them, but hero_pose_open, the in_wall test, must not.

Synthetic, no ROM. In a 20x17 room of plain floor:

  * a 2x2 pit under the hero's right probes: pose_open no, in_wall clear;
  * the same with live magma (glow 4, molten 6): in_wall clear;
  * the hero standing fully on the pit: in_wall clear (the fall is its own
    event);
  * a brick wall (2) under the same probes: still in a wall.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as rpc  # noqa: E402

W, H = rpc.ROOM_W, rpc.ROOM_H
FLOOR, WALL, PIT, GLOW, MOLTEN = 1, 2, 5, 4, 6
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def room(cells: dict[tuple[int, int], int]) -> dict:
    tiles = [FLOOR] * (W * H)
    for (x, y), t in cells.items():
        tiles[y * W + x] = t
    return {"tiles": tiles}


def block(x: int, y: int, tile: int) -> dict[tuple[int, int], int]:
    return {(x + a, y + b): tile for a in (0, 1) for b in (0, 1)}


def in_wall_clear(obs: dict, px: int, py: int) -> bool:
    return qa_sweep.hero_pose_open(rpc.pose_open, dict(obs, x=px, y=py),
                                   px, py, set())


def main() -> int:
    rpc._move["walkable"] = rpc.WALKABLE
    # Probes x+2 / x+13, feet rows y+8 / y+15: at (67, 72) the right probes
    # sit in column 10, the left ones in column 8, both feet rows in row 10.
    px, py = 67, 72
    pit = room(block(10, 10, PIT))
    check(not rpc.pose_open(dict(pit, x=px, y=py), px, py),
          "the pilot still treats a pit edge as closed")
    check(in_wall_clear(pit, px, py),
          "a hero beside a pit, a probe over its edge, is not in a wall")
    for tile, name in ((GLOW, "glowing"), (MOLTEN, "molten")):
        check(in_wall_clear(room(block(10, 10, tile)), px, py),
              f"a hero beside {name} magma is not in a wall")
    check(in_wall_clear(pit, 76, 72),
          "a hero standing on the pit is not in a wall (the fall is its own event)")
    check(not in_wall_clear(room(block(10, 10, WALL)), px, py),
          "a hero overlapping brick wall is still in a wall")
    print(f"{'FAIL' if failures else 'PASS'} test_qa_sweep_in_wall_pit "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
