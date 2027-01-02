#!/usr/bin/env python3
"""#2077: every objective cell of every dungeon is reachable, over many seeds.

A live playtest read the "!" room as unreachable (it was: behind a combat
seal). This sweep pins the topology half of that question for good: for each
of the nine stages and SEEDS run seeds, the map's goal cells (the seven
mission-graph objectives the Compass "!" walks through, the Farfold Cache and
the Colossus room) are reachable from the seeded entry cell through real
doors, and every door is two-way, so the map's corridors never lie about a
one-way route.

scripts/quintra_topology.py mirrors the cartridge maze, and
test_mission_graph.py pins its mission graph to the live ROM. Pure Python,
about ten seconds.
"""
from collections import deque

from quintra_topology import (
    dungeon_cache_cell, dungeon_entry_cell, dungeon_maze_neighbor,
    dungeon_size, mission_graph,
)

SEEDS = 1500
OPPOSITE = (2, 3, 0, 1)   # DIR_N/E/S/W
OBJECTIVES = ("trial", "sigil", "warden", "waystone",
              "deep_warden", "deep_switch", "deep_gate")


def seeds(count: int):
    """Deterministic 32-bit seeds: the fixtures other tests use, then an LCG."""
    yield from (0, 1, 0xCAFE1234, 0xCAFE1235, 0x51A6D00D, 0xDEADBEEF,
                0xFFFFFFFF)
    x = 0x2077
    for _ in range(count):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        yield x ^ (x >> 11) ^ ((x << 7) & 0xFFFFFFFF)


def reach(size: int, seed: int, stage: int, start: int) -> dict[int, int]:
    queue = deque([start])
    dist = {start: 0}
    while queue:
        cell = queue.popleft()
        for direction in range(4):
            nxt = dungeon_maze_neighbor(cell, size, direction, seed, stage)
            if nxt is not None and nxt not in dist:
                dist[nxt] = dist[cell] + 1
                queue.append(nxt)
    return dist


def check(stage: int, seed: int) -> int:
    size = dungeon_size(stage)
    tag = f"stage {stage + 1} seed {seed:08x}"
    for cell in range(size):
        for direction in range(4):
            nxt = dungeon_maze_neighbor(cell, size, direction, seed, stage)
            if nxt is None:
                continue
            back = dungeon_maze_neighbor(nxt, size, OPPOSITE[direction],
                                         seed, stage)
            assert back == cell, (
                f"{tag}: door {cell}->{nxt} (dir {direction}) is one-way, "
                f"the far side leads to {back}")
    entry = dungeon_entry_cell(size, seed, stage)
    dist = reach(size, seed, stage, entry)
    graph = mission_graph(size, seed, stage)
    goals = {name: graph[name] for name in OBJECTIVES}
    goals["cache"] = dungeon_cache_cell(size, seed, stage)
    goals["boss"] = size - 1
    for name, cell in goals.items():
        assert 0 <= cell < size, f"{tag}: {name} cell {cell} outside the dungeon"
        assert cell in dist, (
            f"{tag}: {name} cell {cell} unreachable from entry {entry}; "
            f"reached {sorted(dist)}")
    missing = sorted(set(range(size)) - dist.keys())
    assert not missing, f"{tag}: cells {missing} unreachable from entry {entry}"
    return dist[size - 1]


def main() -> None:
    checked = 0
    boss_min, boss_max = 255, 0
    for seed in seeds(SEEDS):
        for stage in range(9):
            d = check(stage, seed)
            boss_min, boss_max = min(boss_min, d), max(boss_max, d)
            checked += 1
    print(f"[objective-reachability] PASS {checked} stage dungeons "
          f"({SEEDS + 7} seeds x 9 stages): every objective, the cache and "
          f"the Colossus room reachable from the entry, all doors two-way; "
          f"entry->boss {boss_min}..{boss_max} rooms")


if __name__ == "__main__":
    main()
