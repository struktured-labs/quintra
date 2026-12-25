#!/usr/bin/env python3
"""Live-ROM contract for generated optional Farfold Cache expeditions."""
import re
from quintra_tmp import tmp_path  # never /tmp (#1073)
from pathlib import Path

from pyboy import PyBoy
import quintra_map_view
from test_stage_archetypes import generated_room
from quintra_topology import (
    STAGE_START, cache_court, dungeon_cache_cell, dungeon_maze_neighbor, dungeon_size,
)


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
ENTITY_SIZE = 28
MAX_ENTITIES = 32
ENT_ENEMY = 2
ENEMY_BUBBLE = 44
ENEMY_AUX_BUBBLE_IMMORTAL = 0xB7
ENT_PICKUP = 3
PICKUP_FARFOLD_RELIC = 19
RUN_FARFOLD_CACHE_BIT = 0x02
SCREEN_ROOM = 5
SCREEN_MAP = 8
BGT_VOID = 0
BGT_MAP_BIG_CACHE = 123


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(name)
    return int(match.group(1), 16)


RS, PL, EN, TM, BOTTOM, WORLD_W, WORLD_H, LARGE, SEALED, PUZZLE_LOCKED, SCREEN = map(
    addr,
    (
        "_run_state", "_player", "_entities", "_room_tilemap",
        "_room_world_bottom", "_room_world_width", "_room_world_height",
        "_procgen_current_room_is_large", "_room_combat_sealed",
        "_room_puzzle_locked", "_loop_current_screen",
    ),
)


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def get16(pb, address):
    return pb.memory[address] | pb.memory[address + 1] << 8


def settle(pb, frames=90):
    for _ in range(frames):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 120
        pb.tick()


def clear_hostiles(pb):
    for slot in range(MAX_ENTITIES):
        base = EN + slot * ENTITY_SIZE
        if pb.memory[base] == ENT_ENEMY:
            pb.memory[base] = pb.memory[base + 1] = 0


def farfold_entities(pb):
    return [
        EN + slot * ENTITY_SIZE
        for slot in range(MAX_ENTITIES)
        if pb.memory[EN + slot * ENTITY_SIZE] == ENT_PICKUP
        and pb.memory[EN + slot * ENTITY_SIZE + 1] & 1
        and pb.memory[EN + slot * ENTITY_SIZE + 17] == PICKUP_FARFOLD_RELIC
    ]


def map_node(pb, cell):
    # The dungeon view follows the hero (#328); callers look from a room
    # that keeps the cell on screen.
    xy = quintra_map_view.node_xy(pb, cell)
    assert xy is not None, f"cell {cell} is off the Compass view"
    return pb.memory[0x9800 + xy[1] * 32 + xy[0]]


def open_compass(pb):
    pb.button_press("select")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_MAP:
                settle(pb, 30)
                return
    finally:
        pb.button_release("select")
    raise AssertionError("SELECT did not enter Farfold Compass")


def close_compass(pb):
    pb.button_press("b")
    try:
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                settle(pb, 30)
                return
    finally:
        pb.button_release("b")
    raise AssertionError("B did not return from Farfold Compass")


def cross(pb, direction):
    clear_hostiles(pb)
    pb.memory[SEALED] = 0
    pb.memory[PUZZLE_LOCKED] = 0
    x, y = {
        0: (72, 0),
        1: (232, 60),
        2: (72, 232),
        3: (0, 60),
    }[direction]
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    settle(pb, 120)


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        settle(pb, 240)
        pb.button("start")
        settle(pb, 30)
        pb.button("a")
        settle(pb, 90)
        assert pb.memory[SCREEN] == SCREEN_ROOM

        seed = sum(pb.memory[RS + 2 + i] << (i * 8) for i in range(4))
        size = dungeon_size(0)
        cache = dungeon_cache_cell(size, seed, 0)

        # The optional destination is earned map knowledge: the first SELECT
        # keeps it blank, while a visited or charted cache room shows the
        # LOOT node, still semantically separate from the required GOAL.
        # Look from the room next to the cache, so its cell is on screen,
        # then put the hero back before the Compass closes.
        entry_room = pb.memory[RS + 1]
        lookout = next(
            cell for cell in (
                dungeon_maze_neighbor(cache, size, direction, seed, 0)
                for direction in range(4)) if cell is not None)
        pb.memory[RS + 1] = STAGE_START[0] + lookout
        open_compass(pb)
        assert map_node(pb, cache) == BGT_VOID, (
            f"cache cell {cache} was revealed before it was visited")
        pb.memory[RS + 1] = entry_room
        close_compass(pb)
        seen_offset = (20, 29, 31, 33)[cache // 8]
        seen_before = pb.memory[RS + seen_offset]
        pb.memory[RS + seen_offset] = seen_before | (1 << (cache % 8))
        pb.memory[RS + 1] = STAGE_START[0] + lookout
        open_compass(pb)
        assert map_node(pb, cache) == BGT_MAP_BIG_CACHE, (
            f"known cache cell {cache} lacks its optional LOOT node")
        pb.memory[RS + 1] = entry_room
        close_compass(pb)
        pb.memory[RS + seen_offset] = seen_before

        # Enter the cache through its one real maze edge. Since #78 the
        # Riftwild gate lands on the seeded foyer, and BGT_PORTAL is now an
        # intra-stage rift well, so neither is a generic "next room" hop.
        # The shared fixture crosses the reciprocal edge in the live ROM,
        # so all room banks and runtime orchestration still execute.
        pb.stop(save=False)
        target = STAGE_START[0] + cache
        pb = generated_room(0, seed, local_room=cache, keep_running=True)
        settle(pb, 120)
        assert pb.memory[RS + 1] == target
        assert pb.memory[LARGE] == 1
        assert (pb.memory[WORLD_W], pb.memory[WORLD_H]) == (248, 248)

        relics = farfold_entities(pb)
        assert len(relics) == 1, f"cache spawned {len(relics)} relics"
        relic = relics[0]
        # One of four corners (#1820; test_cache_court.py holds every corner
        # and framing to its place).
        rx, ry = get16(pb, relic + 3), get16(pb, relic + 7)
        corner, *_ = cache_court(seed, 0, cache)
        assert (rx > 124, ry > 124) == (bool(corner & 1), bool(corner & 2)), (
            f"relic at {rx},{ry}, not in corner {corner}")
        item_index = pb.memory[relic + 18]
        # Stage 1's cache pays the Prism Shard stage relic (#256), not a
        # class stat orb; test_stage_perks.py covers the relics themselves.
        assert item_index == 0xA0, item_index
        # The altar is real collision-world architecture, not a marker.
        tx, ty = rx >> 3, ry >> 3
        assert pb.memory[
            BOTTOM + (ty - 17) * 31 + tx if ty >= 17
            else TM + ty * 20 + tx if tx < 20
            else addr("_room_world_extension") + ty * 11 + tx - 20] == 23

        guards = [EN + slot * ENTITY_SIZE for slot in range(MAX_ENTITIES)
                  if pb.memory[EN + slot * ENTITY_SIZE] == ENT_ENEMY]
        assert len(guards) >= 4, f"cache only has {len(guards)} guards"
        put16(pb, PL + 9, rx)
        put16(pb, PL + 11, ry)
        settle(pb, 12)
        assert farfold_entities(pb) == [relic], "relic could be stolen before combat"
        assert not (pb.memory[RS + 28] & RUN_FARFOLD_CACHE_BIT)
        put16(pb, PL + 9, 72)
        put16(pb, PL + 11, 60)
        # A game frame can span more than one PyBoy tick. Let the move land
        # before the guards vanish: otherwise a pickup pass that already
        # matched the hero on the relic finishes after the clear and takes it.
        settle(pb, 6)

        clear_hostiles(pb)
        settle(pb, 360)
        assert farfold_entities(pb) == [relic], (
            "optional relic expired before the player could explore to it")

        # An unkillable Bubble (one in eight in Shadow Keep / Golden Temple
        # pools) is avoid-only: it must not keep the relic refused (#226).
        bubble = next(EN + slot * ENTITY_SIZE for slot in range(MAX_ENTITIES)
                      if not pb.memory[EN + slot * ENTITY_SIZE + 1] & 1)
        for k in range(ENTITY_SIZE):
            pb.memory[bubble + k] = 0
        pb.memory[bubble] = ENT_ENEMY
        pb.memory[bubble + 1] = 0x03
        put16(pb, bubble + 3, 40)
        put16(pb, bubble + 7, 40)
        pb.memory[bubble + 14] = 6
        pb.memory[bubble + 17] = ENEMY_BUBBLE
        pb.memory[bubble + 19] = ENEMY_AUX_BUBBLE_IMMORTAL

        inventory_before = bytes(pb.memory[PL + 24 + i] for i in range(16))
        put16(pb, PL + 9, rx)
        put16(pb, PL + 11, ry)
        settle(pb, 12)
        assert pb.memory[RS + 28] & RUN_FARFOLD_CACHE_BIT
        assert not farfold_entities(pb), "claimed cache relic remained active"
        inventory_after = bytes(pb.memory[PL + 24 + i] for i in range(16))
        assert inventory_after == inventory_before, (
            "a stage relic is a perk, not an inventory item")
        assert pb.memory[RS + 95] & 1, "Prism Shard bit not set"
        assert pb.memory[addr('_room_major_reward_pending')] > 100
        settle(pb, 125)
        assert pb.memory[SCREEN] == 10, "relic lacks its claim card"
        assert pb.memory[addr('_dialog_topic')] == item_index, 'claim card names a different relic'
        settle(pb, 30)
        pb.screen.image.save(tmp_path('quintra-treasure-claim.png'))
        pb.button('a')
        settle(pb, 30)
        assert pb.memory[SCREEN] == SCREEN_ROOM

        # Leave along the cache arm's unique edge. Its Compass icon clears,
        # and returning to the reliquary cannot farm a second permanent item.
        neighbors = [
            (direction, dungeon_maze_neighbor(cache, size, direction, seed, 0))
            for direction in range(4)
        ]
        neighbors = [(direction, cell) for direction, cell in neighbors
                     if cell is not None]
        assert len(neighbors) == 1, neighbors
        direction, neighbor = neighbors[0]
        cross(pb, direction)
        assert pb.memory[RS + 1] == STAGE_START[0] + neighbor
        open_compass(pb)
        assert map_node(pb, cache) != BGT_MAP_BIG_CACHE, (
            "claimed cache remained marked as unclaimed LOOT")
        close_compass(pb)
        cross(pb, direction ^ 2)
        assert pb.memory[RS + 1] == target
        assert not farfold_entities(pb), "cache relic respawned after backtrack"

        pb.screen.image.save(ROOT / "tmp" / "farfold-cache-claimed.png")
    finally:
        pb.stop(save=False)

    print(
        f"[farfold-cache] PASS seed={seed:08x} cell={cache} "
        f"item={item_index} persistent + one-shot + Compass LOOT"
    )


if __name__ == "__main__":
    main()
