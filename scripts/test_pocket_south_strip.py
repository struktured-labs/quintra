#!/usr/bin/env python3
"""ROM regression (#1601): no monster is left behind a pocket's south wall.

The Rime chamber (Verdant Hollow) and the Mire Ferry (Toxic Mire) are stamped
over a generated 31x31 field. Both footprints end on row 28, so row 29 is a
one-tile strip between the pocket's south wall and the field's border. The
stamp swept procgen's monsters out of the footprint only, and the enemy
keep-out stopped at row 28, so a pack placed on that strip stayed there. Once
the pocket's wall and a run of pillars closed it off, nothing could reach it,
and the room could never be cleared (seed 0x7C3E9A51: two Gloam Leeches under
the Rime chamber; lane 4's soak stalled two heroes on them). The keep-out now
runs to the field's bottom wall, so the pocket's eviction moves them out.

For each pocket and sampled seed this checks, 16 frames after the room is
built (two eviction beats):
  * no live monster is centred on the strip under the footprint, and
  * every live monster in the room stands on a tile the hero can reach, and
  * a monster planted on the strip (y 224, and a flier's y 231 and 232) with
    AI frozen is moved out by the pocket's eviction. This is the case every
    seed exercises, Ferry included; the soak seed is the natural one.
"""
import os
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import ferry_cell_candidates, rime_cell_candidates  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402

PUZZLE_RIME_ROOM = 7
BGT_WALL = 2
FIELD = 31
SOAK_SEED = 0x7C3E9A51          # lane 4's soak seed (#1601)
SEEDS = (SOAK_SEED, 0xCAFE1234, 0x4D1A7E01, 0xB0A75EED)
if os.environ.get("POCKET_SEEDS"):
    SEEDS = tuple(int(s, 16) for s in os.environ["POCKET_SEEDS"].split(","))

# name, stage, candidates, rime_live, footprint x0, y0, w, h
POCKETS = (
    ("rime", 1, rime_cell_candidates, 1, 21, 15, 9, 14),
    ("ferry", 4, ferry_cell_candidates, 3, 18, 11, 12, 18),
)

A = tsa.addr
EN, PL = tsa.EN, tsa.PL
LIVE, CELL, KIND = A("_rime_live"), A("_rime_cell"), A("_room_puzzle_kind")
FREEZE = A("_room_freeze_beats")
TM, EXT, BOT = A("_room_tilemap"), A("_room_world_extension"), A("_room_world_bottom")


def world_tiles(pb):
    mem = pb.memory
    grid = [[0] * FIELD for _ in range(FIELD)]
    for y in range(FIELD):
        for x in range(FIELD):
            if y < 17:
                grid[y][x] = mem[TM + y * 20 + x] if x < 20 else mem[EXT + y * 11 + x - 20]
            else:
                grid[y][x] = mem[BOT + (y - 17) * FIELD + x]
    return grid


def s16(lo, hi):
    v = lo | hi << 8
    return v - 0x10000 if v & 0x8000 else v


def monsters(pb):
    mem = pb.memory
    out = []
    for slot in range(32):
        e = EN + slot * 28
        if mem[e] == 2 and mem[e + 1] & 1:       # ENT_ENEMY, EF_ACTIVE
            x, y = s16(mem[e + 3], mem[e + 4]), s16(mem[e + 7], mem[e + 8])
            out.append((slot, mem[e + 17], x, y))
    return out


def reach(grid, start):
    walk = lambda t: t not in tsa.HARD_SCENERY and t != BGT_WALL  # noqa: E731
    seen, q = {start}, deque([start])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < FIELD and 0 <= ny < FIELD and (nx, ny) not in seen \
                    and walk(grid[ny][nx]):
                seen.add((nx, ny))
                q.append((nx, ny))
    return seen


# Under both pockets (x 208 is column 26). A ground walker can only stand at
# y 224 in the strip; a small flier (6 px envelope) also at y 231..233, which
# centres it on the border row (#1601 review). Each must be moved out.
PLANT_X = 208
PLANT_YS = (224, 231, 232)


def planted(pb, name, seed):
    """Set a live monster down on the strip with AI frozen (eviction still
    runs) and check the pocket moves it out within two eviction beats."""
    for y in PLANT_YS:
        live = monsters(pb)
        assert live, f"{name} {seed:08X}: no live monster to plant"
        slot = live[0][0]
        e = EN + slot * 28
        tsa.put16(pb, e + 3, PLANT_X)
        tsa.put16(pb, e + 7, y)
        for _ in range(16):
            pb.memory[FREEZE] = 40
            pb.tick()
        mem = pb.memory
        x2, y2 = s16(mem[e + 3], mem[e + 4]), s16(mem[e + 7], mem[e + 8])
        assert mem[e] == 2 and mem[e + 1] & 1, (
            f"{name} {seed:08X}: planted slot {slot} at y {y} was killed, not moved")
        assert (x2, y2) != (PLANT_X, y), (
            f"{name} {seed:08X}: a monster planted at ({PLANT_X},{y}) under the "
            f"pocket was never evicted")


def check(name, stage, cands_of, live, x0, y0, w, h, seed):
    cands = cands_of(seed, stage)
    assert cands, f"{name} {seed:08X}: no candidate cell"
    pb = tsa.generated_room(stage, seed, local_room=cands[0], keep_running=True)
    try:
        if pb.memory[CELL] != cands[0] or pb.memory[LIVE] != live:
            # rime_pick_cell can give a floor no pocket (a Law altar owns the
            # deepest free cell, #1035); then there is nothing to check here.
            print(f"[pocket-strip] {name} {seed:08X}: SKIP, no pocket in cell "
                  f"{cands[0]} (cell {pb.memory[CELL]}, live {pb.memory[LIVE]})")
            return 0
        assert pb.memory[KIND] == PUZZLE_RIME_ROOM
        pb.tick(16)
        grid = world_tiles(pb)
        mem = pb.memory
        hx, hy = s16(mem[PL + 9], mem[PL + 10]), s16(mem[PL + 11], mem[PL + 12])
        start = ((hx + 8) >> 3, (hy + 12) >> 3)
        seen = reach(grid, start)
        assert len(seen) > 50, f"{name} {seed:08X}: hero start {start} reaches {len(seen)} tiles"
        stuck = [m for m in monsters(pb) if ((m[2] + 8) >> 3, (m[3] + 8) >> 3) not in seen]
        assert not stuck, (f"{name} {seed:08X}: monsters (slot, kind, x, y) on tiles the "
                           f"hero cannot reach: {stuck}")
        strip = y0 + h
        under = [m for m in monsters(pb) if (m[3] + 8) >> 3 >= strip
                 and (m[2] + 8) >> 3 >= x0 - 1]
        assert not under, (f"{name} {seed:08X}: monsters (slot, kind, x, y) on row "
                           f"{strip} under the pocket: {under}")
        planted(pb, name, seed)
        print(f"[pocket-strip] {name} {seed:08X} cell {cands[0]}: strip clear, "
              f"{len(monsters(pb))} monsters all reachable, planted bodies evicted")
        return 1
    finally:
        pb.stop(save=False)


def main():
    checked = 0
    for pocket in POCKETS:
        for seed in SEEDS:
            checked += check(*pocket, seed)
    assert checked >= len(POCKETS), f"only {checked} pockets were built"
    print(f"[pocket-strip] PASS ({checked} pockets)")


if __name__ == "__main__":
    main()
