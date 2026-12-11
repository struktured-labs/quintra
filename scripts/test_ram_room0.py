#!/usr/bin/env python3
"""#203: no Facet Ram in stage 1's room 0; its weight elsewhere is unchanged.

The Ram's rear-only armor and 6-damage rear shot killed 8-HP ranged heroes
in the run's first room within seconds. procgen swaps a rolled Ram there for
a Blue Crawler after the same roll, so the room keeps its body count. On main
before the change, each seed below rolled Rams into cell 0 (0xBC416558 rolled
five). The control checks that a Ram still spawns in another stage-1 cell.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stage_archetypes import EN, generated_room  # noqa: E402
from test_enemy_spawn_terrain import ENT_ENEMY, EF_ACTIVE, ENTITY_SIZE  # noqa: E402

ENEMY_FACET_RAM = 33
# seed -> live body count in stage 1 room 0 (unchanged by the swap)
ROOM0_SEEDS = {0xBC416558: 16, 0x5A78DF09: 18, 0x96E7D26B: 17}
CONTROL = (0xBC416558, 3)   # stage 1 room 3 still has a Ram


def enemy_ids(seed, local):
    ids = []

    def probe(pb, _tiles):
        for slot in range(32):
            base = EN + slot * ENTITY_SIZE
            if (pb.memory[base] == ENT_ENEMY
                    and pb.memory[base + 1] & EF_ACTIVE):
                ids.append(pb.memory[base + 17])

    generated_room(0, seed, local_room=local, probe=probe)
    return ids


def main():
    for seed, bodies in ROOM0_SEEDS.items():
        ids = enemy_ids(seed, 0)
        assert ENEMY_FACET_RAM not in ids, (
            f"seed {seed:#x}: Facet Ram in stage 1 room 0: {sorted(ids)}")
        assert len(ids) == bodies, (
            f"seed {seed:#x}: room 0 has {len(ids)} bodies, want {bodies}")
    seed, local = CONTROL
    ids = enemy_ids(seed, local)
    assert ENEMY_FACET_RAM in ids, (
        f"seed {seed:#x} room {local}: Ram no longer spawns outside room 0: "
        f"{sorted(ids)}")
    print(f"[ram-room0] PASS no Facet Ram in stage 1 room 0 across "
          f"{len(ROOM0_SEEDS)} Ram seeds; room {local} control keeps its Ram")


if __name__ == "__main__":
    main()
