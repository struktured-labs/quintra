#!/usr/bin/env python3
"""Live-ROM contract (#172): a rune boulder the hero can pass looks passable.

Sauran walks Riftwild rune boulders innately. On room load the boulder tile
(id 100) must hold the open-boulder art (cracked stone, gold rune) in the
glowing BGPAL_CRACK palette, and the champion must walk through it. Wolfkin
without the Titan Glove keeps the closed boulder in the wall palette and is
stopped by it.
"""

import re
from pathlib import Path

from pyboy import PyBoy
from quintra_vignettes import mute_after_class_select
from test_boulder_refuse import (
    BGT_GATE_BOULDER, CLASS_SELECT, FACE_E, INTRO, PLAYER, ROM, ROOM, SCREEN,
    TILEMAP, TITLE, ROOM_W, WAYGEAR_OWNED, release, until_screen,
    wait_room_live,
)
from test_will_max import clear_arena, press

ROOT = Path(__file__).resolve().parent.parent
BGPAL_WALL = 1
BGPAL_CRACK = 4


def open_art():
    src = (ROOT / "src/render/gate_boulder.c").read_text()
    body = re.search(r"bgt_gate_boulder_open\[16\] = \{([^}]*)\}", src).group(1)
    return [int(b, 16) for b in re.findall(r"0x[0-9A-Fa-f]+", body)]


def vram_tile(pb, tile):
    lcdc = pb.memory[0xFF40]
    base = 0x8000 + tile * 16 if lcdc & 0x10 else 0x9000 + ((tile ^ 0x80) - 0x80) * 16
    return [pb.memory[0, base + i] for i in range(16)]


def boot(class_id):
    # Works with the intro muted (Makefile / CI default) or kept.
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(3000):
        if pb.memory[SCREEN] in (INTRO, TITLE):
            break
        pb.tick()
    if pb.memory[SCREEN] == INTRO:
        pb.tick(30)
        press(pb, "start")
    assert until_screen(pb, TITLE, 2400) >= 0, "did not reach the title"
    pb.tick(30)
    press(pb, "start")
    assert until_screen(pb, CLASS_SELECT, 200) >= 0, "did not reach class select"
    pb.tick(30)
    for _ in range(class_id):
        press(pb, "down")
        pb.tick(6)
    press(pb, "a")
    mute_after_class_select(pb, ROM, settle=30)
    assert until_screen(pb, ROOM, 400) >= 0, "did not reach the first room"
    wait_room_live(pb)
    assert pb.memory[PLAYER] == class_id
    return pb


def session(class_id, passable):
    pb = boot(class_id)
    try:
        release(pb)
        clear_arena(pb)
        pb.memory[PLAYER + WAYGEAR_OWNED] = 0
        art = vram_tile(pb, BGT_GATE_BOULDER)
        if passable:
            assert art == open_art(), ("Sauran: boulder VRAM is not the open art", art)
        else:
            assert art != open_art(), "Wolfkin without the Glove sees the open art"
        # A boulder column right in front of the champion.
        px, py = 80, 72
        pb.memory[PLAYER + 13] = FACE_E
        tx = (px + 16) >> 3
        for ty in range(py >> 3, (py + 16 + 7) >> 3):
            pb.memory[TILEMAP + ty * ROOM_W + tx] = BGT_GATE_BOULDER
            pb.memory[TILEMAP + ty * ROOM_W + tx + 1] = BGT_GATE_BOULDER
        start_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        pb.button_press("right")
        for _ in range(60):
            pb.memory[PLAYER + 15] = 120
            pb.tick()
        pb.button_release("right")
        end_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        name = ("Wolfkin", "Sauran")[class_id]
        if passable:
            assert end_x >= (tx + 2) * 8, (
                f"{name} stopped at x {end_x} instead of crossing the boulders at {tx * 8}")
        else:
            # The collision box is inset a few px from the 16 px sprite.
            assert end_x - start_x <= 4, (
                f"{name} walked into a boulder it cannot pass (x {start_x} -> {end_x})")
        return name, start_x, end_x
    finally:
        pb.stop(save=False)


def palette_contract():
    # WAYGEAR_BOULDER_ATTR is what room load and a Glove grant poke into
    # every boulder cell: the gold crack palette exactly when passable.
    hdr = (ROOT / "src/game/waygear.h").read_text()
    assert "(WAYGEAR_CAN_PASS_BOULDER() ? BGPAL_CRACK : BGPAL_WALL)" in hdr
    tiles = (ROOT / "src/render/tiles.h").read_text()
    assert re.search(r"#define BGPAL_CRACK\s+%d\b" % BGPAL_CRACK, tiles)
    assert re.search(r"#define BGPAL_WALL\s+%d\b" % BGPAL_WALL, tiles)


def main():
    palette_contract()
    for class_id, passable in ((1, True), (0, False)):
        name, a, b = session(class_id, passable)
        verdict = "crossed" if passable else "was stopped by"
        print(f"  {name}: {'open' if passable else 'closed'} boulder art; "
              f"{verdict} the boulders (x {a} -> {b})")
    print("[boulder-passable] PASS Sauran sees and walks open rune boulders; "
          "Wolfkin without the Glove sees closed ones and is stopped")


if __name__ == "__main__":
    main()
