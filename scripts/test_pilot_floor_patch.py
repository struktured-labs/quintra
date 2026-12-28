#!/usr/bin/env python3
"""#1659: the pilot sees boss bar v2 floor patches (boss_floor.h).

A Blood Rain pool is aimed at the hero's feet and warns before it burns; a
person steps off. The cart leaves the collision tile plain floor (the patch
is a palette), so the pilot used to stand in it: 46% of the stage-8 arena's
damage. Pure Python, no ROM:

  - observation_grid paints every patch cell as hazard floor;
  - floor_patch_escape walks off a patch the feet are on, by the shortest
    way out, also from the middle of a patch wider than one tile;
  - not into a boss's body, while another way leads out (#1872);
  - it says nothing off a patch, or with no patches;
  - a patch cell over a wall stays a wall.

usage: PYTHONPATH=scripts uv run --with pyboy python scripts/test_pilot_floor_patch.py
"""
from run_pyboy_checkpoints import (ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
                                   HAZARD_FLOOR, WALKABLE,
                                   floor_patch_escape, observation_grid)
from quintra_pyboy_env import ROOM_H, ROOM_W

FLOOR, WALL = 1, 2


def room(patches, x, y):
    tiles = [WALL if tx in (0, ROOM_W - 1) or ty in (0, ROOM_H - 1) else FLOOR
             for ty in range(ROOM_H) for tx in range(ROOM_W)]
    return {"tiles": tiles, "x": x, "y": y, "floor_patches": patches}


def feet_at(tx, ty, ox=4, oy=4):
    """Sprite top-left whose feet centre (x + 8, y + 12) is in tile tx, ty."""
    return tx * 8 + ox - 8, ty * 8 + oy - 12


def main():
    walk = WALKABLE - HAZARD_FLOOR
    # A 3x2 pool at tiles 10..12 x 6..7.
    pool = [(10, 6, 3, 2, 1)]
    tiles, w, _h = observation_grid(room(pool, 0, 0))
    painted = {(cx, cy) for cy in range(6, 8) for cx in range(10, 13)}
    for cy in range(5, 9):
        for cx in range(9, 14):
            t = tiles[cy * w + cx]
            assert (t in HAZARD_FLOOR) == ((cx, cy) in painted), (cx, cy, t)

    # Feet on the pool's left column, near its left edge: step left.
    x, y = feet_at(10, 6, ox=1)
    assert floor_patch_escape(room(pool, x, y), walk) == ACTION_LEFT
    # On its right column: step right.
    x, y = feet_at(12, 7)
    assert floor_patch_escape(room(pool, x, y), walk) in (ACTION_RIGHT, ACTION_DOWN)
    # A 2x4 vent column at 1..2 x 4..7, feet in its middle: right is the
    # only way out (the left is the wall).
    vent = [(1, 4, 2, 4, 5)]
    x, y = feet_at(1, 5)
    assert floor_patch_escape(room(vent, x, y), walk) == ACTION_RIGHT
    # A 4-wide pool, feet on its second column, top row against the wall:
    # the shortest way out is left (one step), not right (three).
    wide = [(5, 1, 4, 2, 1)]
    x, y = feet_at(6, 1)
    assert floor_patch_escape(room(wide, x, y), walk) in (ACTION_LEFT, ACTION_DOWN)
    # #1872: a boss's body on the short side: out the other way. Boxed in by
    # it on every side, still the shortest way.
    x, y = feet_at(10, 6, ox=1)
    west = {"kind": "body", "x0": x - 30, "x1": x + 4, "y0": 0, "y1": 200, "delay": 0}
    body = {**room(pool, x, y), "hazards": [west]}
    assert floor_patch_escape(body, walk) not in (0, ACTION_LEFT)
    ring = [west] + [{**west, "x0": a, "x1": b, "y0": c, "y1": d} for a, b, c, d in (
        (x + 12, x + 60, 0, 200), (0, 300, y - 30, y + 9), (0, 300, y + 15, y + 60))]
    assert floor_patch_escape({**body, "hazards": ring}, walk) == ACTION_LEFT
    # Off a patch, or with none: nothing.
    x, y = feet_at(15, 10)
    assert floor_patch_escape(room(pool, x, y), walk) == 0
    assert floor_patch_escape(room([], x, y), walk) == 0
    # A patch over a wall cell leaves the wall a wall.
    tiles, w, _h = observation_grid(room([(0, 3, 2, 2, 5)], 0, 0))
    assert tiles[3 * w + 0] == WALL and tiles[3 * w + 1] in HAZARD_FLOOR
    print("[pilot-floor-patch] PASS patches read as hazard floor; the pilot "
          "steps off a pool, a vent column and a wide pool the shortest way")


if __name__ == "__main__":
    main()
