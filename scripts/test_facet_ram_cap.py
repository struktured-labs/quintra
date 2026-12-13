#!/usr/bin/env python3
"""ROM regression (#1010): at most two Facet Rams in a stage 1-2 ordinary room.

Each draw of the stage pool rolls its own species, so stage 1's room 10 on
the stage-state seed (0x51A6D00D, every hero's quintra-stage-01-* state)
spawned four 30-HP rear-armoured Rams among 14 hostiles, and the pilot
stalled there as Sauran, Picsean and Vespine. new_monsters_post_spawn now
caps Rams at two in an ordinary stage 1-2 room. Extras become the stage's
ordinary pack species (capped_keep_body, #641), so the head count holds.
This checks:
  * that seeded room 10: Rams <= 2, the same 14 hostiles, and every
    rethemed body is ordinary fodder of stage 1's pool;
  * a scan of further stage-1 and stage-2 cells: no ordinary room keeps
    more than two Rams.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_stage_archetypes as tsa  # noqa: E402
from quintra_topology import dungeon_size  # noqa: E402

FACET_RAM = 33
SEED = 0x51A6D00D                  # make_stage_states' stage-1 run seed
ROOM10_HOSTILES = 14               # room 10's spawn count before #1010
ROOT = Path(__file__).resolve().parent.parent
EN = tsa.EN
SCAN = [(0, SEED, c) for c in (4, 7, 13, 16)] + \
       [(0, 0xCAFE1234, c) for c in (10, 13)] + \
       [(1, SEED, c) for c in (4, 10)]


def stage_pool(stage):
    """Stage pool enemy ids from the generated tables."""
    import re
    src = (ROOT / "src/generated/stages.c").read_text() \
        if (ROOT / "src/generated/stages.c").exists() else ""
    m = re.search(r"stage_pool_ids\[[^\]]*\]\[[^\]]*\]\s*=\s*\{(.*?)\};",
                  src, re.S)
    if not m:
        return None
    rows = re.findall(r"\{([^}]*)\}", m.group(1))
    ids = [int(x, 0) for x in re.findall(r"0x[0-9A-Fa-f]+|\d+", rows[stage])]
    return ids


def hostiles(pb):
    """Content ids of the live enemy bodies."""
    return [pb.memory[EN + i * 28 + 17] for i in range(32)
            if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1]


def room(stage, seed, cell):
    pb = tsa.generated_room(stage, seed, local_room=cell, keep_running=True)
    for _ in range(10):
        pb.tick()
    kinds = hostiles(pb)
    boss = pb.memory[tsa.addr("_procgen_current_room_is_boss")]
    pb.stop(save=False)
    return kinds, boss


def main():
    pool = stage_pool(0)
    kinds, _ = room(0, SEED, 10)
    rams = kinds.count(FACET_RAM)
    print(f"  stage 1 room 10 seed {SEED:08X}: {len(kinds)} hostiles, "
          f"{rams} Facet Rams: {sorted(kinds)}")
    assert rams <= 2, f"room 10 keeps {rams} Facet Rams"
    assert len(kinds) == ROOM10_HOSTILES, (
        f"room 10 has {len(kinds)} hostiles, not {ROOM10_HOSTILES}: the"
        " extras were dropped, not rethemed")
    if pool is not None:
        stray = [k for k in kinds if k not in pool]
        assert not stray, f"bodies outside stage 1's pool: {stray}"
    for stage, seed, cell in SCAN:
        if cell >= dungeon_size(stage):
            continue
        k, boss = room(stage, seed, cell)
        n = k.count(FACET_RAM)
        print(f"  stage {stage + 1} cell {cell:2d} seed {seed:08X}: "
              f"{len(k)} hostiles, {n} Rams{' (arena)' if boss else ''}")
        if not boss:
            assert n <= 2, f"stage {stage + 1} cell {cell} keeps {n} Rams"
    print("[facet-ram-cap] PASS")


if __name__ == "__main__":
    main()
