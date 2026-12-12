#!/usr/bin/env python3
"""The PyBoy pilot slides off a door lip instead of freezing on it (#935).

Mid-fight, _pilot_action drops any d-pad step that would leave by a door, so
a retreat cannot carry the hero out and back in (a two-room shuttle). A hero
already standing on the lip whose every beat backs out then never moved
again: the Normal QA sweep froze Sauran and Vespine on the north lip of
stage-7 room 146 (a kind-7 body hugging them, 15 hostiles) and Corvin and
Picsean on the west lip of Void room 192, until they died or the task ended.

door_lip_sidestep() supplies an in-room move for that blocked step: along
the wall away from the nearest hostile, else the other way, else back in
(a 12 px body in a 16 px doorway always has slack to slide).
This drives it on compact synthetic rooms. No ROM.

  uv run --with pyboy python scripts/test_pilot_door_lip.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP)

W, H, FLOOR, WALL, DOOR = 20, 17, 1, 2, 3


def room(doors=(), walls=()):
    tiles = [FLOOR] * (W * H)
    for x in range(W):
        tiles[x] = tiles[(H - 1) * W + x] = WALL
    for y in range(H):
        tiles[y * W] = tiles[y * W + W - 1] = WALL
    for x, y in doors:
        tiles[y * W + x] = DOOR
    for x, y in walls:
        tiles[y * W + x] = WALL
    return tiles


def obs(x, y, tiles, hostiles):
    return {"x": x, "y": y, "tiles": tiles, "world_mode": 0,
            "hostiles": [{"x": hx, "y": hy} for hx, hy in hostiles]}


def check(label, got, want):
    ok = got in want
    print(f"{'PASS' if ok else 'FAIL'} {label}: {got:#04x}")
    return ok


def main() -> int:
    north = room(doors=((9, 0), (10, 0)))
    west = room(doors=((0, 8), (0, 9)))
    results = []
    # Room 146: on the north lip, a body hugging from below, retreat = UP.
    o = obs(72, 1, north, [(72, 14)])
    assert pilot.steps_out_door(o, ACTION_UP), "fixture: UP must leave by the door"
    results.append(check("north lip slides along the wall, away from the body",
                         pilot.door_lip_sidestep(o, ACTION_UP), {ACTION_LEFT}))
    o = obs(72, 1, north, [(60, 14)])
    results.append(check("north lip picks the side away from a body to the west",
                         pilot.door_lip_sidestep(o, ACTION_UP), {ACTION_RIGHT}))
    # Room 192: on the west lip, wardens to the east, retreat = LEFT.
    o = obs(1, 58, west, [(30, 60)])
    assert pilot.steps_out_door(o, ACTION_LEFT), "fixture: LEFT must leave by the door"
    results.append(check("west lip slides along the wall",
                         pilot.door_lip_sidestep(o, ACTION_LEFT),
                         {ACTION_UP, ACTION_DOWN}))
    # The away side is walled (the doorway's west jamb): take the other side.
    jamb = room(doors=((9, 0), (10, 0)), walls=((8, 1), (8, 2)))
    o = obs(70, 1, jamb, [(72, 14)])
    results.append(check("walled away side falls back to the other side",
                         pilot.door_lip_sidestep(o, ACTION_UP), {ACTION_RIGHT}))
    results.append(check("no blocked step, no move",
                         pilot.door_lip_sidestep(obs(72, 60, north, []), 0), {0}))
    results.append(warden_field_edge())
    ok = all(results)
    print(f"[pilot-door-lip] {'PASS' if ok else 'FAIL'} {sum(results)}/{len(results)}")
    return 0 if ok else 1


def warden_field_edge() -> bool:
    """#986: on the Warden's field route_world holds (0) until the arch
    wakes. A fight step over the field's path edge used to be dropped with
    nothing in its place, freezing Wolfkin on screen 17's north edge for
    4,500 frames beside a 1-HP Dread Bell. It now slides along the edge."""
    w = h = 31
    tiles = [35] * (w * h)                           # BGT_GRASS
    for i in range(w):
        tiles[i] = tiles[(h - 1) * w + i] = 39       # tree line
        tiles[i * w] = tiles[i * w + w - 1] = 39
    for x in range(7, 13):
        tiles[x] = pilot.BGT_PATH                    # north exit
    o = dict(world_mode=True, world_screen=3, world_tiles=tiles,
             world_width=248, world_height=248, tiles=tiles[:20 * 17],
             x=72, y=4, riftwild_flags=0x00, bosses=1, room=19,
             entered_from=0xFF, hostiles=[{"x": 100, "y": 8}],
             projectiles=[], hazards=[], iframes=0, loop_counter=0,
             screen=pilot.SCREEN_ROOM, mp=0, class_id=0)
    assert pilot.world_goal_screen(o) == (3, False), "fixture: the Warden's field"
    assert pilot.steps_out_door(o, ACTION_UP), "fixture: UP must leave the field"
    real = pilot._controller_action
    pilot._controller_action = lambda obs, elapsed: ACTION_UP
    try:
        pilot.reset_pilot()
        acts = {pilot._pilot_action(o, e) & 0x0F for e in range(1, 20)}
    finally:
        pilot._controller_action = real
    return check("a Warden field's edge slides along it instead of freezing (#986)",
                 acts.pop() if len(acts) == 1 else 0xFF, {ACTION_LEFT})


if __name__ == "__main__":
    raise SystemExit(main())
