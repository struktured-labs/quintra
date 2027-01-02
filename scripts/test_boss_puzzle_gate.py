#!/usr/bin/env python3
"""Live-ROM contract (#2066): the Colossus door waits for the dungeon's
Trial and Waystone puzzles, whichever kinds they are.

Stages 1 and 2 draw the Push Seal into one of those two slots (puzzle_pool.c),
so this is what makes the stage-1 Push Seal mandatory when a run has one.
From the sanctuary, with every other prerequisite met, the hero walks into
the boss door: held with the Trial unsolved, held with the Waystone
unsolved, let through with both solved.
"""
import sys

from pyboy import PyBoy
from test_boss_threshold import (
    DOORS, ROM, ROOM_W, BGT_DOOR, addr, put_at_edge,
)
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_direction, dungeon_maze_neighbor,
    dungeon_size,
)

TRIAL, WAYSTONE = 1 << 0, 1 << 7          # run_state.h, dungeon_puzzles (rs+27)
FULL = TRIAL | (1 << 3) | (1 << 6) | WAYSTONE


def main():
    rs, player, ents, tm, sealed, large, ww, wh, cx, cy = map(addr, (
        "_run_state", "_player", "_entities", "_room_tilemap", "_room_combat_sealed",
        "_procgen_current_room_is_large", "_room_world_width", "_room_world_height",
        "_room_camera_x", "_room_camera_y"))
    fails = []
    for stage in (0, 1):
        pb = PyBoy(str(ROM), window="null", cgb=True)
        try:
            pb.tick(240); pb.button("start"); pb.tick(30); pb.button("a"); pb.tick(90)

            def calm():
                for i in range(32 * 28):
                    pb.memory[ents + i] = 0
                pb.memory[sealed] = 0

            calm()
            size = dungeon_size(stage)
            sanctuary = size - 2
            seed = sum(pb.memory[rs + 2 + i] << (i * 8) for i in range(4))
            source = next(c for c in range(size) if c != sanctuary and any(
                dungeon_maze_neighbor(c, size, d, seed, stage) == sanctuary
                for d in range(4)))
            approach = dungeon_direction(source, sanctuary)
            boss_dir = dungeon_direction(sanctuary, sanctuary + 1)
            pb.memory[rs + 11] = stage
            pb.memory[rs + 1] = STAGE_START[stage] + source
            pb.memory[rs + 6] = 0xFF
            pb.memory[large] = 0
            pb.memory[ww], pb.memory[wh] = 160, 136
            pb.memory[cx] = pb.memory[cy] = 0
            pb.memory[rs + 23] = 0xFF                 # every stage's Sigil
            pb.memory[rs + 27] = FULL
            pb.memory[rs + 28] = (1 << 7) | (1 << 2)
            for x, y in DOORS[approach]:
                pb.memory[tm + y * ROOM_W + x] = BGT_DOOR
            put_at_edge(pb, player, approach)
            for _ in range(240):
                pb.tick()
                if pb.memory[rs + 1] == STAGE_BOSS_ROOM[stage] - 1:
                    break
            assert pb.memory[rs + 1] == STAGE_BOSS_ROOM[stage] - 1, \
                f"stage {stage + 1}: could not enter the sanctuary"
            pb.tick(60)
            name = ("up", "right", "down", "left")[boss_dir]
            for label, bits, want in (("Trial unsolved", FULL & ~TRIAL, False),
                                      ("Waystone unsolved", FULL & ~WAYSTONE, False),
                                      ("both solved", FULL, True)):
                pb.memory[rs + 27] = bits
                calm()
                put_at_edge(pb, player, boss_dir)
                pb.button_press(name)
                entered = None
                for _ in range(150):
                    pb.memory[player + 15] = 120
                    pb.tick()
                    if pb.memory[rs + 1] != STAGE_BOSS_ROOM[stage] - 1:
                        entered = pb.memory[rs + 1]
                        break
                pb.button_release(name)
                pb.tick(20)
                got = entered == STAGE_BOSS_ROOM[stage]
                print(f"[boss-gate] stage {stage + 1} {label:17}: "
                      f"{'let through' if got else 'held at the door'}", flush=True)
                if got != want or (entered is not None and not got):
                    fails.append(f"stage {stage + 1} {label}: entered room {entered}")
        finally:
            pb.stop(save=False)
    for f in fails:
        print("  FAIL", f)
    print(f"[boss-gate] {'FAIL' if fails else 'PASS'} the Colossus door waits for the Trial "
          "and the Waystone, the Push Seal among them")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
