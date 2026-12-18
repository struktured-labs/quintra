#!/usr/bin/env python3
"""Live-ROM contract (#741): a large Colossus never draws into the south
wall row or the HUD.

large_boss_draw places the Mire (stage 5) art from the entity (the Blood
Hydra, stage 8, was one until #1306 made it a BG coil, and the Frost Spider,
stage 4, until #1505 replaced it with the BG Frost Wyrm), and movement only
clears the hitbox, so a
boss standing on the south edge used to draw its bottom row over the wall
row and 1 px into the HUD window. The draw now lifts the art (never the
entity) so its bottom row ends where the wall row begins.

For each large boss, in the real Normal fight: hold the entity at the lowest
spot its hitbox allows, then check that

  * every boss OBJ cell ends at or above the wall row (screen y 128 when the
    camera is at the top), so nothing reaches the HUD at y 136;
  * the entity's y is exactly what was held (the hitbox is not moved);
  * away from the wall the art sits where it always did (no lift).
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_stage_states import (advance_to_boss, advance_to_sanctuary,  # noqa: E402
                               boot_to_stage, select_rom_topology,
                               symbol_addresses)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM",
                         ROOT / "rom/working/quintra.gbc")).resolve()
# #1306: the Blood Hydra (7) is a BG coil with sprite heads, not a sprite
# body; test_huge_hydra.py covers it. #1505: so is stage 4's Frost Wyrm
# (test_frost_wyrm.py), whose BG body never leaves its north rows.
STAGES = {4: "Mire"}

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


SHADOW_OAM = 0xC000   # the frame just drawn (hardware OAM lags a DMA)


def boss_cells(pb, pal):
    """Screen-space (x, y) of the large-boss OBJ cells: boss atlas tiles
    40..87 in VRAM bank 1 with the boss's own palette (the Mire's roots and
    other bodies share the tile range but not this attribute)."""
    out = []
    for s in range(40):
        y, x, t, p = (pb.memory[SHADOW_OAM + s * 4 + k] for k in range(4))
        if y and x and 40 <= t < 88 and (p & 0x0F) == (pal | 8):
            out.append((x - 8, y - 16))
    return out


def get16(pb, at):
    v = pb.memory[at] | pb.memory[at + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def put16(pb, at, v):
    v &= 0xFFFF
    pb.memory[at] = v & 0xFF
    pb.memory[at + 1] = v >> 8


def run_stage(rom, addrs, stage):
    name = STAGES[stage]
    ent, player = addrs["_entities"], addrs["_player"]
    world_h, cam_y = addrs["_room_world_height"], addrs["_room_camera_y"]
    noi = rom.with_suffix(".noi").read_text()
    lbi = int(re.search(r"DEF _large_boss_index 0x([0-9A-Fa-f]+)", noi)
              .group(1), 16)
    pb, _, _ = boot_to_stage(rom, addrs, stage, "normal", 0)
    try:
        advance_to_sanctuary(pb, addrs, stage)
        advance_to_boss(pb, addrs, stage)
        for _ in range(60):
            pb.memory[player + 15] = 255
            pb.tick()
            if pb.memory[lbi] < 32:
                break
        idx = pb.memory[lbi]
        check(idx < 32, f"{name}: large boss found (index {idx})")
        if idx >= 32:
            return
        e = ent + idx * 28
        tall = pb.memory[e + 19] == 4
        art_h = 48 if tall else 32
        art_off = 8 if tall else 0        # tall art starts 8 px above e->y
        h = pb.memory[world_h]
        pal = pb.memory[e + 13] & 7

        def hold(y, frames=8):
            seen = []
            for _ in range(frames):
                pb.memory[player + 15] = 255
                put16(pb, e + 7, y)
                pb.tick()
                seen.append((get16(pb, e + 7), pb.memory[cam_y],
                             boss_cells(pb, pal)))
            return seen

        # Low: the hitbox's lowest legal spot, two rows below the wall line.
        low_y = h - 8 - art_h + art_off + 10
        rows = hold(low_y)
        worst = max((max(c[1] for c in cells) + 8 - (128 - cy))
                    for _, cy, cells in rows if cells)
        check(worst <= 0,
              f"{name}: art bottom vs wall row at entity y {low_y}: "
              f"{worst:+d} px (must be <= 0)")
        # The boss's own step may move it a pixel after the write; the draw
        # must not (a lift would show as ~10 px).
        ys = sorted({y for y, _, _ in rows})
        check(all(abs(y - low_y) <= 2 for y in ys),
              f"{name}: entity y stays at {low_y} (+-2 for its own step): {ys}")
        # Clear of the wall: no lift, art top is e->y - art_off on screen.
        mid_y = h // 2 - art_h // 2
        rows = hold(mid_y)   # frame 0 still shows the previous spot
        off = {min(c[1] for c in cells) + cy - (y - art_off)
               for y, cy, cells in rows[1:] if cells}
        check(off == {0},
              f"{name}: art unlifted mid-arena (art top - entity top {sorted(off)})")
        pb.screen.image.save(ROOT / "tmp" / f"large-boss-south-{stage}.png")
    finally:
        pb.stop(save=False)


def main():
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    for stage in STAGES:
        run_stage(ROM, addrs, stage)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: large bosses stay above the south wall row")
    return 0


if __name__ == "__main__":
    sys.exit(main())
