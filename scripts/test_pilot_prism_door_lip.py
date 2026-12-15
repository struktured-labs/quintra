#!/usr/bin/env python3
"""#1214: the Prism planner never plans a pose the door guards refuse.

prism_beat planned on the raw tilemap, where door tiles are walkable. In
Prism room 27 (Easy Corvin, after-stage-1 Riftwild, seed 0xC0FFEE01) it
struck orb (4, 11) from stances on the west door's lip, then stepped for
the door cell itself. While hostiles live, steps_out_door refuses a LEFT at
x <= 12 on a door row, and door_lip_sidestep made it UP, so the hero
shuttled 2 px for 5,000+ frames. door_guard_field makes those poses solid.

  1. door_guard_field: door tiles solid always; the lip beside each door
     solid while hostiles live; CONTROL: no lip without hostiles, and a
     row with no door keeps its edge cells.
  2. Guard sweep: in a room with a door on every edge, every pose the
     painted field leaves open is reached by a step steps_out_door allows.
     CONTROL: on the raw field some open pose is not.
  3. Replay of room 27 itself (scripts/pilot_fixtures/1214-room27-door-
     lip.json, recorded on main a8c869e0 at the stall pose (12, 55), frame
     12305): from a fresh beat, and with the three corridor strikes already
     failed as in the stall, the plan never steps on a door cell and every
     step and strike pose is reachable past steps_out_door. CONTROL: the raw
     field plans the lip stance and then the door cell, as main did. The
     pilot's own beat there is not refused at the door.

A replay, not a live run: #1218/#1206 moved the Easy Corvin C0FFEE01 route
off room 27, and a live check would test whichever room the route reaches.

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_pilot_prism_door_lip.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import json  # noqa: E402

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402

FAILS: list[str] = []
W, H = pilot.ROOM_W, pilot.ROOM_H
FLOOR, WALL, DOOR = 1, 2, pilot.BGT_DOOR
FIXTURE = ROOT / "scripts/pilot_fixtures/1214-room27-door-lip.json"
# The corridor stances main gave up on before it planned the door cell.
STALL_FAILED = ((2, 9), (1, 9), (1, 8))


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def room_with_doors() -> list[int]:
    tiles = [FLOOR] * (W * H)
    for x in range(W):
        tiles[x] = tiles[(H - 1) * W + x] = WALL
    for y in range(H):
        tiles[y * W] = tiles[y * W + W - 1] = WALL
    mx, my = W // 2, H // 2
    for d in (0, 1):
        tiles[(my + d) * W] = DOOR                 # west
        tiles[(my + d) * W + W - 1] = DOOR         # east
        tiles[mx + d] = DOOR                       # north
        tiles[(H - 1) * W + mx + d] = DOOR         # south
    return tiles


HOSTILE = [{"kind": 4, "x": 80, "y": 60}]


def field_units() -> None:
    print("[units] door_guard_field")
    tiles = room_with_doors()
    my = H // 2
    at = lambda f, x, y: f[y * W + x]  # noqa: E731
    lip = pp.door_guard_field({"hostiles": HOSTILE}, tiles, W, H)
    calm = pp.door_guard_field({"hostiles": []}, tiles, W, H)
    check(at(lip, 0, my) == WALL and at(calm, 0, my) == WALL,
          "a door tile is solid with or without hostiles")
    check(at(lip, 1, my) == WALL and at(lip, 1, my + 1) == WALL,
          "the west lip beside the door is solid while hostiles live")
    check(at(lip, 2, my) == FLOOR, "the west lip is one column (x <= 13)")
    check(at(calm, 1, my) == FLOOR,
          "CONTROL: no lip without hostiles (the guards stand down)")
    check(at(lip, 1, my - 2) == FLOOR,
          "CONTROL: a row with no door keeps its edge cells")
    check(tiles[my * W] == DOOR, "the observation's own tiles are untouched")


def guard_sweep() -> None:
    print("[units] every open pose is reachable past the door guards")
    pilot._move["walkable"] = pilot.WALKABLE
    tiles = room_with_doors()
    painted = pp.door_guard_field({"hostiles": HOSTILE}, tiles, W, H)

    def refused(field: list[int]) -> list[tuple]:
        bad = []
        steps = ((pilot.ACTION_LEFT, 1, 0), (pilot.ACTION_RIGHT, -1, 0),
                 (pilot.ACTION_UP, 0, 1), (pilot.ACTION_DOWN, 0, -1))
        for py in range(-8, H * 8):
            for px in range(-8, W * 8):
                if not pp.grid_pose_open(field, W, H, px, py):
                    continue
                for pad, ox, oy in steps:
                    # A step that lands here from one pixel back.
                    obs = {"x": px + ox, "y": py + oy, "tiles": tiles,
                           "hostiles": HOSTILE}
                    if pilot.steps_out_door(obs, pad):
                        bad.append((px, py, pad))
        return bad

    bad = refused(painted)
    check(not bad, f"no open pose needs a refused step ({bad[:3]})")
    raw = refused(tiles)
    west_lip = [b for b in raw if 0 <= b[0] <= 12 and b[2] == pilot.ACTION_LEFT]
    check(bool(west_lip), "CONTROL: the raw field has in-room west-lip poses "
          f"only a refused LEFT reaches ({west_lip[:2]})")


def approach_refused(obs: dict, px: int, py: int) -> bool:
    """A one-pixel step onto (px, py) from any side that the guard refuses."""
    for pad, ox, oy in ((pilot.ACTION_LEFT, 1, 0), (pilot.ACTION_RIGHT, -1, 0),
                        (pilot.ACTION_UP, 0, 1), (pilot.ACTION_DOWN, 0, -1)):
        if pilot.steps_out_door({**obs, "x": px + ox, "y": py + oy}, pad):
            return True
    return False


def plan_faults(obs: dict, tiles: list[int], w: int, edges) -> list:
    """Door cells stepped on and poses the door guard will not let the hero
    reach, along a prism plan."""
    faults = []
    for kind, arg in edges:
        if kind == "step":
            cx, cy = arg
            if tiles[cy * w + cx] == DOOR:
                faults.append(("door", arg))
            elif approach_refused(obs, cx * 8 - 2, cy * 8 - 8):
                faults.append(("lip", arg))
        else:
            _, pose, _ = arg
            if pose[0] < 0 or pose[1] < 0 or approach_refused(obs, *pose):
                faults.append(("stance", pose))
    return faults


def replay() -> None:
    print("[replay] Prism room 27 at main's stall pose")
    obs = json.loads(FIXTURE.read_text())
    gates = pilot.passable_gates(obs.get("class_id", -1), obs.get("waygear_owned", 0))
    pilot._move["walkable"] = pilot.move_walkable(obs, gates)
    tiles, w, h = pilot.observation_grid(obs)
    puzzle = obs["puzzle"]
    raised, k = puzzle["prism_raised"] & 1, pp.kit(obs["class_id"])
    start = pp._start_cell(obs, w, h)
    check(puzzle["kind"] == pp.PUZZLE_PRISM and puzzle["locked"]
          and obs["hostiles"] and not pp.threatened(obs, puzzle)
          and (obs["x"], obs["y"]) == (12, 55),
          "fixture: a locked Prism, hostiles alive, the planner in charge, "
          "hero at (12, 55)")
    guarded = pp.door_guard_field(obs, tiles, w, h)
    stall = frozenset((raised, c) for c in STALL_FAILED)
    for label, failed in (("a fresh beat", frozenset()),
                          ("the stall's failed stances", stall)):
        plan = pp.prism_plan(guarded, w, h, puzzle["prism_class"], raised,
                             start, k, failed)
        faults = plan_faults(obs, tiles, w, plan[0]) if plan else ["no plan"]
        check(plan is not None and not faults,
              f"{label}: the plan keeps off the door and its lip "
              f"({plan and plan[0][:4]}, {faults[:2]})")
        raw = pp.prism_plan(tiles, w, h, puzzle["prism_class"], raised,
                            start, k, failed)
        raw_faults = plan_faults(obs, tiles, w, raw[0]) if raw else []
        check(bool(raw_faults),
              f"CONTROL: {label} on the raw field plans {raw_faults[:2]}")
    raw = pp.prism_plan(tiles, w, h, puzzle["prism_class"], raised, start, k,
                        stall)
    check(raw is not None and ("step", (0, 8)) in raw[0],
          "CONTROL: main's stall plan stepped onto door cell (0, 8)")
    # prism_beat itself, the way the pilot reaches the planner: audit the
    # plan it caches, with and without the stall's failed stances.
    signature = ("prism", raised)
    for label, failed in (("a fresh beat", ()), ("the stall", STALL_FAILED)):
        pp.reset()
        pp._state["room"] = pp._room_key(obs)
        pp._state["failed"] = {(signature, c) for c in failed}
        pp.prism_beat(obs, puzzle, 100)
        plans = [v for v in pp._state.get("plans", {}).values() if v]
        faults = [f for v in plans for f in plan_faults(obs, tiles, w, v[0])]
        check(len(plans) == 1 and not faults,
              f"prism_beat, {label}: its plan keeps off the door and its lip "
              f"({faults[:2]})")
    pp.reset()
    pilot.reset_pilot()
    pad = pilot.controller_action(obs, 100) & 0x0F
    check(pad != 0 and not pilot.steps_out_door(obs, pad),
          f"the pilot's beat there moves and is not refused ({pad:#04x})")


def main() -> int:
    field_units()
    guard_sweep()
    replay()
    print(f"[pilot-prism-door-lip] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
