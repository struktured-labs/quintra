#!/usr/bin/env python3
"""The RIFTWILD arrival sign on a panning field (#739).

A Riftwild field is wider than the screen, and the sign is painted in world
space, so a persistent sign read as a stray "ILD" once the camera panned.
It now plays the dungeon's two-second beat and row 1 streams back. Checked:
  * a dungeon countdown carried through the doorway does not cut it short:
    RIFTWILD is on row 1 at arrival and still there 100 frames later;
  * then it fades to plain terrain and the timer is spent;
  * a Pack round trip (a full redraw of the same field) does not repaint it.
"""
import re
from pathlib import Path

from pyboy import PyBoy


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SCREEN_ROOM = 5
SCREEN_INVENTORY = 9
BGT_DOOR = 3
RIFTWILD = (76, 77, 78, 79, 80, 77, 81, 82)


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(name)
    return int(match.group(1), 16)


(RS, PL, EN, TM, SCREEN, TICKS, SEALED, LARGE, WORLD_W, WORLD_H,
 ORIGIN_X, ORIGIN_Y) = map(addr, (
    "_run_state", "_player", "_entities", "_room_tilemap",
    "_loop_current_screen", "_room_district_label_ticks",
    "_room_combat_sealed", "_procgen_current_room_is_large",
    "_room_world_width", "_room_world_height",
    "_room_bg_origin_x", "_room_bg_origin_y",
))


def tick(pb, count):
    for _ in range(count):
        pb.tick()


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    tick(pb, 240)
    pb.button("start")
    tick(pb, 30)
    pb.button("a")
    for _ in range(240):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            for slot in range(32):
                entity = EN + slot * 28
                if pb.memory[entity] == 2:
                    pb.memory[entity] = pb.memory[entity + 1] = 0
            pb.memory[PL + 2] = 12
            pb.memory[PL + 15] = 200
    assert pb.memory[SCREEN] == SCREEN_ROOM
    return pb


def row_at(pb, x, y, width):
    ox, oy = pb.memory[ORIGIN_X], pb.memory[ORIGIN_Y]
    return tuple(
        pb.memory[0, 0x9800 + ((oy + y) & 31) * 32 + ((ox + x + i) & 31)]
        for i in range(width))


def main():
    pb = boot()
    try:
        # A live dungeon countdown must not survive the step into Rift Wild.
        pb.memory[TICKS] = 100
        pb.memory[RS + 17] = 1          # world_mode
        pb.memory[RS + 18] = 0          # world_screen
        pb.memory[SEALED] = 0
        pb.memory[LARGE] = 0
        pb.memory[WORLD_W], pb.memory[WORLD_H] = 160, 136
        for tx, ty in ((19, 8), (19, 9)):
            pb.memory[TM + ty * 20 + tx] = BGT_DOOR
        put16(pb, PL + 9, 144)
        put16(pb, PL + 11, 60)
        seen = None
        for f in range(180):
            pb.memory[PL + 15] = 200
            pb.tick()
            if row_at(pb, 6, 1, 8) == RIFTWILD:
                seen = f
                break
        assert pb.memory[RS + 17] == 1
        assert seen is not None, f"no RIFTWILD on arrival: {row_at(pb, 6, 1, 8)}"
        assert pb.memory[WORLD_W] > 160 or pb.memory[WORLD_H] > 136, (
            "expected a panning Riftwild field")
        for _ in range(100):
            pb.memory[PL + 15] = 200
            pb.tick()
        assert row_at(pb, 6, 1, 8) == RIFTWILD, (
            "RIFTWILD faded early (a dungeon countdown leaked through)")
        for _ in range(60):
            pb.memory[PL + 15] = 200
            pb.tick()
        assert pb.memory[TICKS] == 0, f"sign timer still {pb.memory[TICKS]}"
        assert row_at(pb, 6, 1, 8) != RIFTWILD, "RIFTWILD never faded (#739)"
        # A Pack round trip redraws the whole field: no second sign.
        tick(pb, 30)
        pb.button_press("start"); tick(pb, 4); pb.button_release("start")
        for _ in range(90):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_INVENTORY:
                break
        assert pb.memory[SCREEN] == SCREEN_INVENTORY, "Pack did not open"
        tick(pb, 20)
        pb.button_press("b"); tick(pb, 4); pb.button_release("b")
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[SCREEN] == SCREEN_ROOM, "Pack did not close"
        for _ in range(30):
            pb.memory[PL + 15] = 200
            pb.tick()
            assert row_at(pb, 6, 1, 8) != RIFTWILD, (
                "a redraw of the same field repainted RIFTWILD")
    finally:
        pb.stop(save=False)
    print("[riftwild-label] PASS RIFTWILD plays its arrival beat, fades, "
          "and a redraw keeps the terrain")


if __name__ == "__main__":
    main()
