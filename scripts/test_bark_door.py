#!/usr/bin/env python3
"""A wayfarer bark strip never outlives a door step (#932).

A bark raises the HUD (WY 136 -> 128) and shows one lore line for 2 s. The
expiry lived only in bark_update(), which runs while a speaking pickup is
updated, and a door step does not run hud_init(). A hero leaving the
speaker's room inside the 2 s therefore kept the strip up for good (QA: the
stage-9 Void court, 6,000+ frames across three rooms), and bark_state stayed
"showing" so no later room re-armed its own bark.

Live ROM: plant a showing bark, cross a real generated door into a room with
no speaker, and require the HUD window back at 136 and the bark re-armed.

usage: uv run --with pyboy python scripts/test_bark_door.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_doors as D  # noqa: E402
from pyboy import PyBoy  # noqa: E402
from quintra_topology import STAGE_START, dungeon_maze_neighbor, dungeon_size  # noqa: E402

BARK, SYS_TIME = D.addr("_bark_state"), D.addr("_sys_time")
HUD_WY, BARK_WY = 136, 128
PICKUP = 3


def strip_after_door(direction=1):
    pb = PyBoy(str(D.ROM), window="null", cgb=True)
    for _ in range(240): pb.tick()
    pb.button("start")
    for _ in range(30): pb.tick()
    pb.button("a")
    for _ in range(240): pb.tick()
    for i in range(32):
        ep = D.EN + i * 28
        if pb.memory[ep] in (2, PICKUP):   # no hostile, no speaker
            pb.memory[ep] = pb.memory[ep + 1] = 0
    stage, size = 2, dungeon_size(2)
    seed = sum(pb.memory[D.RS + 2 + i] << (i * 8) for i in range(4))
    cell, target = next(
        (c, t) for c, t in ((c, dungeon_maze_neighbor(c, size, direction, seed, stage))
                            for c in range(size - 3))
        if t is not None and t < size - 3)
    pb.memory[D.RS + 11] = stage
    pb.memory[D.RS + 1] = STAGE_START[stage] + cell
    pb.memory[D.RS + 6] = 0xFF
    pb.memory[D.LARGE] = 0
    pb.memory[D.WORLD_W], pb.memory[D.WORLD_H] = 160, 136
    pb.memory[D.CAMERA_X] = pb.memory[D.CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    for tx, ty in D.EDGE_TILES[direction]:
        pb.memory[D.TM + ty * 20 + tx] = 3
    x, y = D.EDGE_POSITION[direction]
    D.put16(pb, D.PL + 9, x); D.put16(pb, D.PL + 11, y)
    # A bark that has just started: stamp = now, so 2 s have not run out.
    now = (pb.memory[SYS_TIME] >> 3 | pb.memory[SYS_TIME + 1] << 5) & 0x7F
    pb.memory[BARK] = 0x80 | now
    pb.memory[0xFF4A] = BARK_WY
    target_room = STAGE_START[stage] + target
    crossed = None
    for f in range(240):
        pb.tick()
        if crossed is None and pb.memory[D.RS + 1] == target_room:
            crossed = f
        if pb.memory[D.RS + 1] == target_room:
            for i in range(32):
                ep = D.EN + i * 28
                if pb.memory[ep] in (2, PICKUP):
                    pb.memory[ep] = pb.memory[ep + 1] = 0
    wy, state = pb.memory[0xFF4A], pb.memory[BARK]
    pb.stop(save=False)
    return crossed, wy, state


def main():
    crossed, wy, state = strip_after_door()
    assert crossed is not None, "the fixture never crossed its door"
    assert wy == HUD_WY, f"bark strip still up after the door: WY={wy} (want {HUD_WY})"
    assert state == 0, f"next room's bark not re-armed: bark_state={state:#04x}"
    print(f"[bark-door] PASS the strip comes down at the door (crossed at f{crossed}, "
          f"WY={wy}, bark re-armed)")


if __name__ == "__main__":
    main()
