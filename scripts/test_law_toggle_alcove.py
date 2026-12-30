#!/usr/bin/env python3
"""A live Law toggle settles a body into the court, not the alcove (#2045).

A 31x31 dungeon court's Dungeon Law wall runs along row 5, x 21..27, with a
two-tile gap at x 22-23 (WANE) or 25-26 (WAX). When the hero flips the Law,
a body that fitted before the rewrite and does not after is moved to the
nearest clear cell (#1147). That search tried the cell one tile UP first,
which from the old gap is the northeast side hall's alcove (rows 3-4). In
an Inner-district court the pillar pair at (24-25, 4) leaves that alcove
only an 8px slit to the court once the gap is at 25-26: the body could not
come out, the hero could not reach it, and no straight shot did (#2037 is
the same pocket). Now a body the row-5 wall closed over settles downward
first (procgen_settle_spawn_down).

Fixture: stage 3, seed 0xCAFE1234, cell 18 (room 82), an Inner court with a
plain altar at (3..4, 8..9) and the Law in WANE (gap at 22-23). The test
parks one live small body (6x6, by the box rule) asleep in the gap at (176, 40), stands the hero on the
altar and presses A, then checks:
  * fixture: the gap's tile (22, 5) turns to wall, (25, 5) opens, and the
    Inner pillars stand at (24, 4) and (25, 4);
  * the body still fits its spawn rule (qa_sweep's mirror);
  * the hero can reach it: a hero pose flooded through the live map (the
    hero's own rule, room_player_position_clear, at 8 px steps) from the
    central cross overlaps the body's box. Not in the alcove (rows 3-4).
Without the fix the body lands at (176, 32), in the alcove, unreachable.

  uv run --with "pyboy==2.7.0" python scripts/test_law_toggle_alcove.py
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_stage_archetypes as tsa  # noqa: E402
from qa_sweep import ground_pose_blocked, ground_walker  # noqa: E402
from run_pyboy_checkpoints import WALKABLE  # noqa: E402
from test_law_toggle_settles_bodies import body_fits, world_tile  # noqa: E402

STAGE, SEED, CELL, ROOM = 3, 0xCAFE1234, 18, 82
GAP = (176, 40)                 # tiles (22, 5)-(23, 5): the opening in WANE
ALTAR_POSE = (20, 56)           # feet point (28, 68): inside the altar's face
CROSS = (72, 64)                # tiles (9-10, 8-9): the carved central cross
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def hero_reach(mem) -> set[tuple[int, int]]:
    """Every hero pose on the 8 px grid reachable from the central cross."""
    tiles = [world_tile(mem, tx, ty) & 0x7F for ty in range(31) for tx in range(31)]
    seen = {CROSS}
    todo = deque([CROSS])
    while todo:
        x, y = todo.popleft()
        for nx, ny in ((x + 8, y), (x - 8, y), (x, y + 8), (x, y - 8)):
            if (nx, ny) in seen or not (0 <= nx <= 232 and 0 <= ny <= 232):
                continue
            if ground_pose_blocked(tiles, 31, 31, nx, ny) is None:
                seen.add((nx, ny))
                todo.append((nx, ny))
    return seen


def body_box(hitbox: int, kind: int) -> tuple[int, int]:
    ext_x = 14 if hitbox >> 4 >= 10 else 6
    ext_y = 14 if hitbox & 0x0F >= 10 else 6
    if kind == 12:
        ext_x = ext_y = 14
    return ext_x, ext_y


def main() -> int:
    pb = tsa.generated_room(STAGE, SEED, local_room=CELL, keep_running=True)
    mem = pb.memory
    rs, pl, en = tsa.addr("_run_state"), tsa.addr("_player"), tsa.addr("_entities")
    check(mem[rs + 1] == ROOM, f"the fixture enters room {ROOM} (got {mem[rs + 1]})")
    sx, sy = mem[tsa.addr("_law_switch_x")], mem[tsa.addr("_law_switch_y")]
    check((sx, sy) == (3, 8), f"room {ROOM} has its Law altar at (3, 8) (got {(sx, sy)})")
    check(world_tile(mem, 22, 5) in WALKABLE and world_tile(mem, 25, 5) not in WALKABLE,
          "the Law is in WANE: the gap is at 22-23, 25 is wall")
    check(all(world_tile(mem, x, 4) not in WALKABLE for x in (24, 25)),
          "the Inner pillar pair stands at (24, 4) and (25, 4)")

    # A small body that is not a ground walker: its whole 6x6 box must fit,
    # as the Fold Star's did in #2037 (a ground walker takes the hero's rule,
    # which a crystal or spike wall over its head does not block).
    slot = next((i for i in range(32) if mem[en + i * 28] == 2
                 and mem[en + i * 28 + 1] & 0x03 == 0x03
                 and not ground_walker(mem[en + i * 28 + 17])
                 and mem[en + i * 28 + 25] == 0x66), None)
    check(slot is not None, "the room has a live small body (6x6, not a walker) to park")
    if failures:
        print(f"[law-alcove] FAIL {len(failures)}")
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
          f"slot {slot} (kind {kind}) fits in the gap at {GAP} before the toggle")
    pb.button_press("a")
    for _ in range(6):
        pb.tick()
    pb.button_release("a")
    for _ in range(40):
        pb.tick()
    check(world_tile(mem, 22, 5) not in WALKABLE and world_tile(mem, 25, 5) in WALKABLE,
          "fixture: the altar press moved the gap to 25-26")
    x = mem[b + 3] | mem[b + 4] << 8
    y = mem[b + 7] | mem[b + 8] << 8
    alive = mem[b] == 2 and mem[b + 1] & 0x03 == 0x03
    print(f"  slot {slot} now at {(x, y)}, alive {alive}")
    check(alive and body_fits(mem, kind, hitbox, x, y),
          f"the body fits its spawn rule after the toggle (at {(x, y)})")
    ex, ey = body_box(hitbox, kind)
    reach = hero_reach(mem)
    touch = [p for p in reach
             if p[0] <= x + ex and x <= p[0] + 15 and p[1] <= y + ey and y <= p[1] + 15]
    check(bool(touch), f"the hero can reach the body at {(x, y)} "
          f"({len(reach)} hero poses from the cross, {len(touch)} touch it)")
    check(not (24 <= y < 40 and 168 <= x < 216),
          f"the body is not in the side hall's alcove (rows 3-4), at {(x, y)}")
    pb.stop(save=False)
    if failures:
        print(f"[law-alcove] FAIL {len(failures)}")
        return 1
    print("[law-alcove] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
