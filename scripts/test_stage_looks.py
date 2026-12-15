#!/usr/bin/env python3
"""Per-stage dungeon terrain (#1110) on the real ROM.

- Each of the nine dungeons' generated rooms holds its own look in VRAM: all
  eleven terrain tiles (floors, wall, bomb wall, door, pot, block) match
  that stage's rows of src/render/tiles_stage_look_gen.c, byte for byte.
- The Spirit Compass (SELECT) and its return through room_enter leave the
  stage's look in place.
- The stage-4 Colossus arena keeps its quiet floor plane and shows stage 4's
  walls, both on entry and after a Compass round trip (room_enter's resume
  path, which re-uploads the shared atlas). The door path's floor restore
  (tiles_load_stage_floor, called here through the banked-call trampoline)
  finds the look from the wall tile in VRAM, with no WRAM byte for it, and
  writes stage 4's floors.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with "pyboy==2.7.0" \\
        python scripts/test_stage_looks.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import test_boss_identity as tbi
from quintra_vram import vram
from test_compass_map import open_compass, close_compass
from test_enemy_shot_shapes import Caller
from test_stage_archetypes import addr, generated_room

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "src/render/tiles_stage_look_gen.c"
SCREEN, PLAYER = addr("_loop_current_screen"), addr("_player")
STAGE_FLOOR = addr("_tiles_load_stage_floor")
LOOKS, PER_LOOK = 10, 176
# Tile ids (tiles.h) and their offsets in one look (stage_looks.rs order).
SLOTS = {"floor": (1, 0), "crack": (19, 16), "pebble": (20, 32), "wall": (2, 48),
         "bomb": (71, 64), "door": (3, 80), "pot": (32, 96), "block": (25, 112),
         "block_tr": (28, 128), "block_bl": (29, 144), "block_br": (30, 160)}
FLOORS = ("floor", "crack", "pebble")
STAGES = ["Crystal Caverns", "Verdant Hollow", "Ember Depths", "Frost Vault",
          "Toxic Mire", "Shadow Keep", "Golden Temple", "Bloodmoon",
          "Void Sanctum"]
SEED = 0xCAFE1234
FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        FAILS.append(what)


def looks() -> list[bytes]:
    body = re.search(r"stage_look_art\[\d+\] = \{(.*?)\};", GEN.read_text(), re.S).group(1)
    data = bytes(int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", body))
    assert len(data) == LOOKS * PER_LOOK, f"{len(data)} bytes"
    return [data[i * PER_LOOK:(i + 1) * PER_LOOK] for i in range(LOOKS)]


def bg_tile(pb, tile: int) -> bytes:
    """A BG tile's 16 bytes in VRAM bank 0, by the LCDC addressing mode."""
    if pb.memory[0xFF40] & 0x10:
        base = 0x8000 + tile * 16
    else:
        base = 0x9000 + (tile - 256 if tile > 127 else tile) * 16
    return bytes(vram(pb, 0, base, base + 16))


def which(pb, all_looks, slot: str) -> int | None:
    tile, off = SLOTS[slot]
    got = bg_tile(pb, tile)
    for i, look in enumerate(all_looks):
        if look[off:off + 16] == got:
            return i
    return None


def room_looks(all_looks) -> None:
    print("[stage-looks] each dungeon's room holds its own look")
    for stage, name in enumerate(STAGES):
        pb = generated_room(stage, SEED, keep_running=True)
        try:
            pb.tick(20)
            seen = {slot: which(pb, all_looks, slot) for slot in SLOTS}
            check(all(v == stage for v in seen.values()),
                  f"{name}: all eleven terrain tiles are look {stage} ({seen})")
            if stage == 0:
                open_compass(pb, SCREEN, wait_lcd=True)
                close_compass(pb, SCREEN, PLAYER)
                seen = {slot: which(pb, all_looks, slot) for slot in SLOTS}
                check(all(v == 0 for v in seen.values()),
                      f"after the Compass and back: still look 0 ({seen})")
        finally:
            pb.stop(save=False)


def arena_walls(pb, all_looks, when: str) -> None:
    floors = {k: which(pb, all_looks, k) for k in FLOORS}
    rest = {k: which(pb, all_looks, k) for k in SLOTS if k not in FLOORS}
    check(all(v is None for v in floors.values()),
          f"{when}: the arena keeps its quiet floors, not a look's ({floors})")
    check(all(v == 3 for v in rest.values()),
          f"{when}: walls, doors, pots and blocks are stage 4's look 3 ({rest})")


def arena_restore(all_looks) -> None:
    print("[stage-looks] the stage-4 Colossus arena and the floor restore")
    pb, _boss = tbi.enter_boss(3, keep_open=True)
    try:
        arena_walls(pb, all_looks, "arena entry")
        open_compass(pb, SCREEN, wait_lcd=True)
        close_compass(pb, SCREEN, PLAYER)
        arena_walls(pb, all_looks, "back from the Compass")
        Caller(pb).call(STAGE_FLOOR)
        pb.tick(2)
        seen = {k: which(pb, all_looks, k) for k in FLOORS}
        check(all(v == 3 for v in seen.values()),
              f"tiles_load_stage_floor restores stage 4's floors from VRAM ({seen})")
    finally:
        pb.stop(save=False)


def main() -> int:
    all_looks = looks()
    room_looks(all_looks)
    arena_restore(all_looks)
    if FAILS:
        print(f"[stage-looks] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print("[stage-looks] PASS nine dungeons draw their own look, the Compass keeps it, "
          "and the arena exit restores the stage floor from VRAM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
