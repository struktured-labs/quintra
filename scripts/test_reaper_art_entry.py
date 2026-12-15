#!/usr/bin/env python3
"""Live-ROM contract (#1306): the tall Duskharrow brings its own art into the arena.

The tall Duskharrow lives in bank-1 OBJ 40..59. Shadow Keep's Gloam Reaver
mini-boss writes its own art over bank-1 OBJ 40..55, and the stage's OBJ art
is reloaded only when the stage changes, and reaper_pose_load skips a pose
that is "already loaded". So after the mini-boss room, the Colossus could
stand in the Gloam's tiles until its first full pose load.

Fixture: reach the sanctuary before the Shadow Keep boss through the real
transition code, stand in for the mini-boss there (garbage in bank-1 OBJ
40..59, reaper_loaded 0, exactly what the Gloam room leaves), then cross into
the arena. On every frame after that, bank-1 OBJ 40..59 must hold the art
of the pose reaper_loaded names, through the arrival into the first rest.
(Today the arrival fold rewrites all twenty tiles; late_miniboss_convert
also reloads them, so neither is load-bearing alone.)
"""

from make_stage_states import (advance_to_boss, advance_to_sanctuary,
                               boot_to_stage, select_rom_topology,
                               symbol_addresses)
from test_boss_identity import ROM, addr
from test_reaper_animation import BODY_TILES, expected_art

STAGE = 5


def bank1(pb, first, count, data=None):
    pb.memory[0xFF40] &= 0x7F                  # VRAM is CPU-visible with LCD off
    pb.memory[0xFF4F] = 1
    base = 0x8000 + first * 16
    if data is None:
        out = bytes(pb.memory[base:base + count * 16])
    else:
        for k, b in enumerate(data):
            pb.memory[base + k] = b
        out = None
    pb.memory[0xFF4F] = 0
    pb.memory[0xFF40] |= 0x80
    return out


def main():
    select_rom_topology(ROM)
    a = symbol_addresses(ROM)
    loaded = addr("_reaper_loaded")
    pb, _, _ = boot_to_stage(ROM, a, STAGE, "normal", 0)
    advance_to_sanctuary(pb, a, STAGE)
    # What the Gloam Reaver's room leaves behind.
    bank1(pb, 40, 20, bytes((0xA5 + k) & 0xFF for k in range(20 * 16)))
    pb.memory[loaded] = 0
    advance_to_boss(pb, a, STAGE)
    # Every frame, the tiles are the art of the pose reaper_loaded names,
    # through the arrival and into the first rest.
    pl = a["_player"]
    poses, rests, checks = [], 0, 0
    for frame in range(900):
        pb.memory[pl + 15] = 255                   # i-frames: the probe lives
        pb.memory[pl + 2] = pb.memory[pl + 1]
        pose = pb.memory[loaded]
        assert pose < 6, f"frame {frame}: reaper_loaded {pose} after entry"
        # Read VRAM (LCD off for a moment) on each pose change and every
        # 30 frames: toggling the LCD every frame stalls the game loop.
        if not poses or pose != poses[-1] or frame % 30 == 0:
            got = bank1(pb, 40, BODY_TILES)
            assert got == expected_art(pose), (
                f"frame {frame}: bank-1 OBJ 40..59 do not hold pose {pose} "
                f"after a room that overwrote them")
            checks += 1
            rests += pose == 0
        poses.append(pose)
        if rests >= 4:
            break
        pb.tick()
    pb.stop(save=False)
    assert rests >= 4, f"never reached the rest pose to judge: {sorted(set(poses))}"
    print(f"[reaper-art-entry] PASS {frame + 1} frames after a mini-boss room overwrote "
          f"bank-1 OBJ 40..59, {checks} reads: every pose's tiles match (poses {sorted(set(poses))})")


if __name__ == "__main__":
    main()
