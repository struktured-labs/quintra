#!/usr/bin/env python3
"""A Dungeon Law toggle never closes its wall over a body (#1147).

The beta109 QA sweep (Corvin, Normal, Riftwild after stage 7, seed
0xC0FFEE01) flagged enemy_in_wall on a Shade in stage-8 room 174 at
(176, 40). It had not moved there: it was asleep off camera in the Law
wall's opening (tiles 22-23 of row 5), and the hero's shot on the Law Lock
altar moved the opening, writing a pillar over it. Now a body that fitted
its spawn rule before the live rewrite, and does not after, moves to the
nearest cell the rule accepts (procgen_settle_spawn, as a mid-room wave
spawn does, #1098).

The test enters room 174 directly (generated_room, seed 0xC0FFEE01, stage
index 7, cell 11), parks one live body asleep in the opening at (176, 40),
stands the hero on the altar and presses A, then checks:
  * fixture: the opening's tile (22, 5) turns from floor to wall;
  * the body still fits its spawn rule (qa_sweep's mirrors of
    enemy_spawn_position_clear) and has moved off the new wall.
Without the fix the body stays at (176, 40) inside the pillar.

  uv run --with "pyboy==2.7.0" python scripts/test_law_toggle_settles_bodies.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_stage_archetypes as tsa  # noqa: E402
from qa_sweep import ground_pose_blocked, ground_walker  # noqa: E402
from run_pyboy_checkpoints import WALKABLE  # noqa: E402

STAGE, SEED, CELL, ROOM = 7, 0xC0FFEE01, 11, 174
GAP = (176, 40)                 # tiles (22, 5)-(23, 5): the opening in state 0
ALTAR_POSE = (68, 16)           # feet point inside the altar's 16 px square
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def world_tile(mem, x: int, y: int) -> int:
    a = tsa.addr
    if y < 17:
        if x < 20:
            return mem[a("_room_tilemap") + y * 20 + x]
        return mem[a("_room_world_extension") + y * 11 + (x - 20)]
    return mem[a("_room_world_bottom") + (y - 17) * 31 + x]


def body_fits(mem, kind: int, hitbox: int, x: int, y: int) -> bool:
    """qa_sweep's mirror of enemy_spawn_position_clear on the live map."""
    tiles = [world_tile(mem, tx, ty) & 0x7F for ty in range(31) for tx in range(31)]
    if ground_walker(kind):
        return ground_pose_blocked(tiles, 31, 31, x, y) is None
    ext_x = 14 if hitbox >> 4 >= 10 else 6
    ext_y = 14 if hitbox & 0x0F >= 10 else 6
    if kind == 12:                                   # Flutterbat
        ext_x = ext_y = 14
    probes = ((x + 1, y + 1), (x + ext_x, y + 1), (x + 1, y + ext_y),
              (x + ext_x, y + ext_y))
    return all(tiles[(py // 8) * 31 + px // 8] in WALKABLE for px, py in probes)


def main() -> int:
    pb = tsa.generated_room(STAGE, SEED, local_room=CELL, keep_running=True)
    mem = pb.memory
    rs, pl, en = tsa.addr("_run_state"), tsa.addr("_player"), tsa.addr("_entities")
    check(mem[rs + 1] == ROOM, f"the fixture enters room {ROOM} (got {mem[rs + 1]})")
    sx, sy = mem[tsa.addr("_law_switch_x")], mem[tsa.addr("_law_switch_y")]
    check((sx, sy) == (9, 3), f"room {ROOM} has its Law Lock altar at (9, 3) (got {(sx, sy)})")
    before = world_tile(mem, 22, 5)
    check(before in WALKABLE, f"the opening (22, 5) is floor before the toggle (tile {before})")

    slot = next((i for i in range(32) if mem[en + i * 28] == 2
                 and mem[en + i * 28 + 1] & 0x03 == 0x03), None)
    check(slot is not None, "the room has a live body to park")
    if failures:
        print(f"[law-toggle] FAIL {len(failures)}")
        return 1
    b = en + slot * 28
    kind, hitbox = mem[b + 17], mem[b + 25]

    def park() -> None:
        mem[b + 2], mem[b + 3], mem[b + 4] = 0, GAP[0], 0
        mem[b + 6], mem[b + 7], mem[b + 8] = 0, GAP[1], 0
        mem[b + 10] = mem[b + 11] = 0
        mem[pl + 9], mem[pl + 10] = ALTAR_POSE[0], 0
        mem[pl + 11], mem[pl + 12] = ALTAR_POSE[1], 0
        mem[pl + 15] = 120                          # i-frames: nothing interrupts

    park()
    pb.tick()
    park()
    check(body_fits(mem, kind, hitbox, *GAP),
          f"slot {slot} (kind {kind}) fits in the opening at {GAP} before the toggle")
    pb.button_press("a")
    for _ in range(6):
        pb.tick()
    pb.button_release("a")
    for _ in range(40):
        pb.tick()
    after = world_tile(mem, 22, 5)
    check(after not in WALKABLE,
          f"fixture: the altar press moved the wall over (22, 5) (tile {before} -> {after})")
    x = mem[b + 3] | mem[b + 4] << 8
    y = mem[b + 7] | mem[b + 8] << 8
    alive = mem[b] == 2 and mem[b + 1] & 0x03 == 0x03
    print(f"  slot {slot} now at {(x, y)}, alive {alive}")
    check(alive and body_fits(mem, kind, hitbox, x, y),
          f"the body fits its spawn rule after the toggle (at {(x, y)})")
    pb.stop(save=False)
    if failures:
        print(f"[law-toggle] FAIL {len(failures)}")
        return 1
    print("[law-toggle] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
