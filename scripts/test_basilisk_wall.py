#!/usr/bin/env python3
"""A Basilisk's 32x32 body never rests on a wall (#1176).

lane5's beta110 QA sweep (seed 0xC0FFEE01) flagged a Ley Basilisk in five
tasks: in stage-3 room 42 it drifted down to (216, 225)-(218, 227), its coil
3 px into the court's south wall where no champion could reach it.
basilisk_clear sampled five points 24 px apart and 3-4 px inside the body,
so drift could carry the body past them into a wall. Now the whole body
(x-8..x+23, y-16..y+15) must be floor at 8 px spacing, and the coil
(x..x+15, y..y+15) must pass the hero's rule, room_player_position_clear,
as every other ground walker's step does. A spawn that does not fit moves
to the nearest spot that does (basilisk_settle).

The test enters room 42 directly (stage index 2, local cell 1, seed
0xC0FFEE01), stands the hero 48 px west of the body so the camera wakes
it (a body off camera sleeps), holds the hero at full HP, and steers the body's own
drift into each wall in turn (south, west, east, north): every frame it
keeps the beam phase idle and points the drift one way, so the cart's drift
step runs every frame. Every pose must pass the Python mirror of the rule.
Fixture checks make sure the body really moves and really reaches a wall.
On main before the fix the south drive ends at y=227 (fail).

  uv run --with "pyboy==2.7.0" python scripts/test_basilisk_wall.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_stage_archetypes as tsa  # noqa: E402
from qa_sweep import ground_pose_blocked  # noqa: E402
from run_pyboy_checkpoints import WALKABLE  # noqa: E402

STAGE, SEED, CELL, ROOM = 2, 0xC0FFEE01, 1, 42
ENEMY_LEYBEAM = 40
DRIVE_FRAMES = 200          # a 1 px step a frame crosses the whole court
DIRS = ((2, "south"), (3, "west"), (1, "east"), (0, "north"))
BODY_COLS = (-8, 0, 8, 16, 23)      # basilisk_place.c bas_col / bas_row
BODY_ROWS = (-16, -8, 0, 8, 15)
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def world_tiles(mem) -> list[int]:
    a = tsa.addr
    out = []
    for ty in range(31):
        for tx in range(31):
            if ty < 17:
                t = (mem[a("_room_tilemap") + ty * 20 + tx] if tx < 20
                     else mem[a("_room_world_extension") + ty * 11 + (tx - 20)])
            else:
                t = mem[a("_room_world_bottom") + (ty - 17) * 31 + tx]
            out.append(t & 0x7F)
    return out


def body_fault(tiles: list[int], x: int, y: int) -> str | None:
    """basilisk_body_clear in Python: None when the pose is legal."""
    if x < 16 or y < 24 or x + 23 >= 248 or y + 15 >= 248:
        return "off the floor"
    for dy in BODY_ROWS:
        for dx in BODY_COLS:
            t = tiles[((y + dy) // 8) * 31 + (x + dx) // 8]
            if t not in WALKABLE:
                return f"body pixel ({x + dx}, {y + dy}) on tile {t}"
    t = ground_pose_blocked(tiles, 31, 31, x, y)
    if t is not None:
        return f"coil fails the hero's rule (tile {t})"
    return None


def main() -> int:
    pb = tsa.generated_room(STAGE, SEED, local_room=CELL, keep_running=True)
    mem = pb.memory
    rs, pl, en = tsa.addr("_run_state"), tsa.addr("_player"), tsa.addr("_entities")
    check(mem[rs + 1] == ROOM, f"the fixture enters room {ROOM} (got {mem[rs + 1]})")
    for _ in range(30):
        pb.tick()
    slot = next((i for i in range(32)
                 if mem[en + i * 28] == 2 and mem[en + i * 28 + 1] & 1
                 and mem[en + i * 28 + 17] == ENEMY_LEYBEAM), None)
    check(slot is not None, f"room {ROOM} has a live Ley Basilisk")
    if slot is None:
        return 1
    p = en + slot * 28

    def pose() -> tuple[int, int]:
        return mem[p + 3] | mem[p + 4] << 8, mem[p + 7] | mem[p + 8] << 8

    # A body off camera sleeps (entity_visibility.c): stand the hero on the
    # nearest clear pose about 48 px west of it so the camera wakes it.
    tiles = world_tiles(mem)
    bx, by = pose()
    hero = min(((hx, hy) for hy in range(24, 224) for hx in range(16, 224)
                if ground_pose_blocked(tiles, 31, 31, hx, hy) is None),
               key=lambda q: abs(q[0] - (bx - 48)) + abs(q[1] - by))
    mem[pl + 9], mem[pl + 10] = hero[0] & 0xFF, hero[0] >> 8
    mem[pl + 11], mem[pl + 12] = hero[1] & 0xFF, hero[1] >> 8
    for _ in range(60):
        mem[pl + 2] = mem[pl + 1]
        mem[p + 18] = 0
        pb.tick()
    tiles = world_tiles(mem)
    start = pose()
    print(f"  hero placed at {hero}; camera "
          f"{mem[tsa.addr('_room_camera_x')]},{mem[tsa.addr('_room_camera_y')]}")
    fault = body_fault(tiles, *start)
    check(fault is None, f"the settled spawn {start} is clear ({fault or 'ok'})")
    bad: list[str] = []
    for d, name in DIRS:
        before = pose()
        stops = 0
        for _ in range(DRIVE_FRAMES):
            mem[pl + 2] = mem[pl + 1]           # hero hp = hp_max
            mem[p + 19] = 0                     # PHASE: drift
            mem[p + 18] = 0                     # TIMER: no beam
            mem[p + 15] = d                     # drift heading
            mem[p + 16] = 7                     # next tick steps
            last = pose()
            pb.tick()
            if not (mem[p] == 2 and mem[p + 1] & 1):
                break
            now = pose()
            if now == last:
                stops += 1
            fault = body_fault(world_tiles(mem), *now)
            if fault and len(bad) < 8:
                bad.append(f"{name} drive at {now}: {fault}")
        after = pose()
        moved = abs(after[0] - before[0]) + abs(after[1] - before[1])
        check(moved >= 8, f"{name}: the body drifted {before} -> {after}")
        check(stops >= 20, f"{name}: the drift reached a wall and held there "
                           f"({stops} blocked frames)")
    check(not bad, "every pose keeps the whole body on floor"
          + ("" if not bad else ": " + "; ".join(bad)))
    pb.stop(save=False)
    if failures:
        print(f"[basilisk-wall] FAIL {len(failures)} check(s)")
        return 1
    print("[basilisk-wall] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
