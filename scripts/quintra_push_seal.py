#!/usr/bin/env python3
"""The Push Seal's routes (#2065), read from src/game/push_seal.c.

push_seal.c keeps one table of route shapes; quintra-procgen push_seal.rs
copies it and proves every route solvable. Tests ask this module which route
a room holds instead of copying the table a third time.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WAYS = {0: "right", 1: "left", 2: "down", 3: "up"}
STEP = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}
# push_seal.c way_note: the sfx_play_rune degree each way plays.
NOTE = {"right": 3, "left": 2, "down": 0, "up": 4}


def shapes():
    text = (ROOT / "src/game/push_seal.c").read_text()
    body = text.split("// PUSH_SEAL_SHAPES_BEGIN")[1].split("// PUSH_SEAL_SHAPES_END")[0]
    rows = []
    for line in body.splitlines():
        nums = [int(t, 0) for t in re.findall(r"0x[0-9A-Fa-f]+|\d+", line.split("//")[0])]
        if nums:
            rows.append(nums)
    return rows


def route(shape, mirror_x, mirror_y):
    """(start, ways, tiles after each shove) of one variant."""
    n, x, y, *packed = shapes()[shape]
    if mirror_x:
        x = 18 - x
    if mirror_y:
        y = 15 - y
    ways, tiles, at = [], [], (x, y)
    for k in range(n):
        w = (packed[k // 4] >> (2 * (k % 4))) & 3
        if (w < 2 and mirror_x) or (w >= 2 and mirror_y):
            w ^= 1
        ways.append(WAYS[w])
        at = (at[0] + STEP[WAYS[w]][0], at[1] + STEP[WAYS[w]][1])
        tiles.append(at)
    return (x, y), ways, tiles


def variants(stage):
    """Every route stage (1 or 2) can hold."""
    base = 0 if stage == 1 else 8
    return [route(base + s, mx, my) for s in range(8) for mx in (0, 1) for my in (0, 1)]


def for_seed(seed_byte, stage):
    """push_seal_prepare: the room seed's low byte picks shape and mirrors."""
    base = 0 if stage == 1 else 8
    return route(base + (seed_byte & 7), seed_byte & 8, seed_byte & 16)


def live(pb, rs, stage):
    """The route the live room holds (run_state: biome at +0, room at +1)."""
    from quintra_topology import room_seed
    run_seed = sum(pb.memory[rs + 2 + i] << (8 * i) for i in range(4))
    return for_seed(room_seed(run_seed, pb.memory[rs], pb.memory[rs + 1]) & 0xFF, stage)
