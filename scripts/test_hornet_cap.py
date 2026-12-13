#!/usr/bin/env python3
"""ROM regression (#1025): at most six Hornets (four on Easy) in a stage 1-2
ordinary room.

A brood roster (ROOM_ROSTER_BROOD) gives every body the room's primary
species, so stage 1's room 3 on the stage-state seed (0x51A6D00D, every
hero's quintra-stage-01-* state) opened as 18 Hornets on Normal and 11 on
Easy, and the pilot stalled there as Easy Picsean. capped_pick (lattice_guards.c)
now swaps a Hornet past the cap for the stage filler, a Blue Crawler in
stage 1, after the same roll. This checks:
  * seeded room 3 on Normal and on Easy: Hornets <= the cap, the same head
    count as before the cap, and every other body a Blue Crawler;
  * a scan of further stage-1 and stage-2 cells on both difficulties: no
    ordinary room keeps more Hornets than its cap, nor more than two
    Facet Rams (#1010, the same helper).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_stage_archetypes as tsa  # noqa: E402
from quintra_topology import dungeon_size  # noqa: E402

BLUE_CRAWLER, HORNET, FACET_RAM = 0, 2, 33
SEED = 0x51A6D00D                 # make_stage_states' stage-1 run seed
CAP = {"normal": 6, "easy": 4}
ROOM3_BODIES = {"normal": 18, "easy": 11}   # room 3's head count, pre-cap
EN = tsa.EN
SCAN = [(0, SEED, c) for c in (1, 5, 7, 10)] + \
       [(0, 0xCAFE1234, c) for c in (3, 9)] + \
       [(1, SEED, c) for c in (3, 6)]


def hostiles(pb):
    """Content ids of the live enemy bodies."""
    return [pb.memory[EN + i * 28 + 17] for i in range(32)
            if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1]


def room(stage, seed, cell, diff):
    pb = tsa.generated_room(stage, seed, local_room=cell, keep_running=True,
                            difficulty=diff)
    for _ in range(10):
        pb.tick()
    kinds = hostiles(pb)
    boss = pb.memory[tsa.addr("_procgen_current_room_is_boss")]
    pb.stop(save=False)
    return kinds, boss


def main():
    for diff in ("normal", "easy"):
        kinds, _ = room(0, SEED, 3, diff)
        n = kinds.count(HORNET)
        print(f"  {diff:6s} stage 1 room 3 seed {SEED:08X}: {len(kinds)}"
              f" hostiles, {n} Hornets: {sorted(kinds)}")
        assert n <= CAP[diff], f"{diff} room 3 keeps {n} Hornets"
        assert len(kinds) == ROOM3_BODIES[diff], (
            f"{diff} room 3 has {len(kinds)} hostiles, not"
            f" {ROOM3_BODIES[diff]}: the extras were dropped, not swapped")
        stray = [k for k in kinds if k not in (HORNET, BLUE_CRAWLER)]
        assert not stray, f"{diff} room 3 swapped to {stray}, not crawlers"
    for diff in ("normal", "easy"):
        for stage, seed, cell in SCAN:
            if cell >= dungeon_size(stage):
                continue
            k, boss = room(stage, seed, cell, diff)
            h, r = k.count(HORNET), k.count(FACET_RAM)
            print(f"  {diff:6s} stage {stage + 1} cell {cell:2d} seed"
                  f" {seed:08X}: {len(k)} hostiles, {h} Hornets, {r} Rams"
                  f"{' (arena)' if boss else ''}")
            if not boss:
                assert h <= CAP[diff], (
                    f"{diff} stage {stage + 1} cell {cell} keeps {h} Hornets")
                assert r <= 2, (
                    f"{diff} stage {stage + 1} cell {cell} keeps {r} Rams")
    print("[hornet-cap] PASS")


if __name__ == "__main__":
    main()
