#!/usr/bin/env python3
"""#1029: closing a dialog and changing rooms keep the LCD on.

On CGB an LCD-off screen is white. Closing a dialog page used to rebuild the
room with the LCD off for 17-28 frames, a portal for 73, and every slide
ended in a short white blink. lcd_veil.c now rebuilds behind black palettes
with the LCD on. Three arms, each counting LCD-off frames (LCDC bit 7) per
frame:

  dialog  stage-1 wayfarer: open, B closes back to the room
  slide   a compact east door (Zelda slide, staging + settle)
  portal  a rift well under the hero (the blanked procgen rebuild)

Each must show zero LCD-off frames, end with the veil down, show a lit room
(not a black screen), and leave every BG palette in palette RAM equal to the
colours the game last asked for (palette_bg_shadow), so nothing the veil
held back was lost.
"""
import re
from pathlib import Path

from pyboy import PyBoy

import test_dialogue as td
import test_doors as tdr
from quintra_topology import STAGE_START, dungeon_maze_neighbor, dungeon_size

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SCREEN_ROOM, SCREEN_DIALOG = 5, 10
BGT_PORTAL = 34
# A veil lasts as long as the rebuild it hides. Measured on the branch:
# dialog close 29-34 frames, slide settle 7-19, portal 77. The bounds only
# catch a veil that never comes down.
BLACK_LIMIT = {"dialog": 60, "slide": 40, "portal": 120}


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


RS, PL, EN, TM, SCREEN = map(addr, (
    "_run_state", "_player", "_entities", "_room_tilemap",
    "_loop_current_screen"))
VEIL, BG_SHADOW, CAM_X, CAM_Y = map(addr, (
    "_palette_veil", "_palette_bg_shadow", "_room_camera_x", "_room_camera_y"))


class Recorder:
    """Ticks one frame at a time, logging LCD on/off and black frames."""

    def __init__(self, pb):
        self.pb = pb
        self.off = 0
        self.black = 0
        self.longest_black = 0
        self._run = 0

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()
            if not self.pb.memory[0xFF40] & 0x80:
                self.off += 1
            if int(self.pb.screen.ndarray[:, :, :3].max()) < 24:
                self.black += 1
                self._run += 1
                self.longest_black = max(self.longest_black, self._run)
            else:
                self._run = 0


def bg_palette_ram(pb):
    """All 64 BG palette bytes, read through BCPS/BCPD between frames."""
    out = []
    for i in range(64):
        pb.memory[0xFF68] = i
        out.append(pb.memory[0xFF69])
    return out


def assert_settled(pb, rec, label):
    assert rec.off == 0, f"{label}: LCD was off for {rec.off} frames (white on CGB)"
    assert pb.memory[VEIL] == 0, f"{label}: the veil never came down"
    assert rec.longest_black <= BLACK_LIMIT[label], (
        f"{label}: black for {rec.longest_black} frames")
    assert int(pb.screen.ndarray[:, :, :3].max()) >= 24, f"{label}: room is black"
    ram = bg_palette_ram(pb)
    shadow = [pb.memory[BG_SHADOW + i] for i in range(64)]
    assert ram == shadow, (
        f"{label}: BG palette RAM differs from the requested colours: "
        f"{[i // 8 for i in range(64) if ram[i] != shadow[i]]}")
    print(f"  {label}: 0 LCD-off frames, black {rec.longest_black} frames, "
          f"8 BG palettes restored")


def dialog_arm():
    pb, speaker = td.boot_waypoint(0)
    x = pb.memory[speaker + 3] | pb.memory[speaker + 4] << 8
    y = pb.memory[speaker + 7] | pb.memory[speaker + 8] << 8
    td.put16(pb, PL + 9, x)
    td.put16(pb, PL + 11, max(0, y - 20))
    td.tick(pb, 4)
    td.wait_loop_live(pb)
    td.tap(pb, "a")
    assert pb.memory[SCREEN] == SCREEN_DIALOG, "A did not open the dialog"
    td.tick(pb, 30)
    rec = Recorder(pb)
    pb.button_press("b"); rec.tick(6)
    pb.button_release("b")
    for _ in range(240):
        rec.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM and not pb.memory[VEIL]:
            break
    rec.tick(20)
    assert pb.memory[SCREEN] == SCREEN_ROOM, "B did not close the dialog"
    assert_settled(pb, rec, "dialog")
    return pb


def portal_arm(pb):
    """Rift well under the hero: the dungeon portal's blanked rebuild."""
    td.clear_hostiles(pb)
    room = pb.memory[RS + 1]
    px = pb.memory[PL + 9] | pb.memory[PL + 10] << 8
    py = pb.memory[PL + 11] | pb.memory[PL + 12] << 8
    # Feet tile, as room_tick reads it: the hitbox centre's lower half.
    tx, ty = (px + 8) >> 3, (py + 12) >> 3
    for dx in (0, 1):
        for dy in (0, 1):
            if tx + dx < 20 and ty + dy < 17:
                pb.memory[TM + (ty + dy) * 20 + tx + dx] = BGT_PORTAL
    rec = Recorder(pb)
    for _ in range(300):
        rec.tick()
        if pb.memory[RS + 1] != room and not pb.memory[VEIL]:
            break
    assert pb.memory[RS + 1] != room, "the rift well did not move the hero"
    # The portal may chain into a stage card or vignette; let it run out.
    for _ in range(600):
        if pb.memory[SCREEN] == SCREEN_ROOM and not pb.memory[VEIL]:
            break
        rec.tick()
    rec.tick(20)
    assert_settled(pb, rec, "portal")


def slide_arm():
    """test_doors' compact east crossing: staging, slide and settle."""
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240): pb.tick()
    pb.button("start")
    for _ in range(30): pb.tick()
    pb.button("a")
    for _ in range(240): pb.tick()
    td.clear_hostiles(pb)
    stage, size, direction = 2, dungeon_size(2), 1
    seed = sum(pb.memory[RS + 2 + i] << (i * 8) for i in range(4))
    cell, target = next(
        (c, t) for c in range(size - 3)
        for t in [dungeon_maze_neighbor(c, size, direction, seed, stage)]
        if t is not None and t < size - 3)
    pb.memory[RS + 11] = stage
    pb.memory[RS + 1] = STAGE_START[stage] + cell
    pb.memory[RS + 6] = 0xFF
    pb.memory[tdr.LARGE] = 0
    pb.memory[tdr.WORLD_W], pb.memory[tdr.WORLD_H] = 160, 136
    pb.memory[CAM_X] = pb.memory[CAM_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    for tx, ty in tdr.EDGE_TILES[direction]:
        pb.memory[TM + ty * 20 + tx] = 3
    x, y = tdr.EDGE_POSITION[direction]
    td.put16(pb, PL + 9, x); td.put16(pb, PL + 11, y)
    rec = Recorder(pb)
    target_room = STAGE_START[stage] + target
    for _ in range(160):
        rec.tick()
        if pb.memory[RS + 1] == target_room:
            td.clear_hostiles(pb)
    assert pb.memory[RS + 1] == target_room, "the east door did not cross"
    assert pb.memory[0xFF40] & 0x02, "sprites stayed hidden after the slide"
    assert_settled(pb, rec, "slide")
    pb.stop(save=False)


def main():
    pb = dialog_arm()
    portal_arm(pb)
    pb.stop(save=False)
    slide_arm()
    print("[lcd-on] PASS dialog close, door slide and rift portal keep the LCD on")


if __name__ == "__main__":
    main()
