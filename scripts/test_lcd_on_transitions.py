#!/usr/bin/env python3
"""#1029/#1040: dialogs and room changes keep the LCD on.

On CGB an LCD-off screen is white. Closing a dialog page used to rebuild the
room with the LCD off for 17-28 frames, a portal for 73, and every slide
ended in a short white blink. lcd_veil.c now rebuilds behind black palettes
with the LCD on. Three arms, each counting LCD-off frames (LCDC bit 7) per
frame:

  dialog  stage-1 wayfarer: A opens it, A turns to page two, B closes it
          back to the room (#1040 added the open and the page turn). Each
          page's VRAM (both banks) and screen must equal a control run whose
          lcd_veil_up switches the LCD off as the old code did, so every
          STAT-paced write landed.
  door    a compact east door into a stage-2 court. The court is 31x31,
          so this is the veiled rebuild, not a Zelda slide (a slide's
          motion is test_note_palette_handoff's and test_doors')
  portal  a rift well under the hero (the blanked procgen rebuild)

GBDK's font_init and font_load switch the LCD off themselves; dialogs now
load the font through lcd_veil_font_min, which replays them minus those
calls. check_gbdk_font pins the GBDK bytes it relies on.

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
from quintra_vram import vram as vram_bank
from quintra_topology import STAGE_START, dungeon_maze_neighbor, dungeon_size

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SCREEN_ROOM, SCREEN_DIALOG = 5, 10
BGT_PORTAL = 34
# A veil lasts as long as the rebuild it hides. Measured on the branch:
# dialog close 29-34 frames, door 68, portal 77. The door was 11 until
# #1438 raised its veil before the build instead of after it, so the
# frames the old room used to stand frozen now count as black. The bounds
# only catch a veil that never comes down.
BLACK_LIMIT = {"dialog": 60, "door": 120, "portal": 120}
ROM_BYTES = ROM.read_bytes()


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
DIALOG_PAGE, VEIL_UP = addr("_dialog_page"), addr("_lcd_veil_up")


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


def home_call(at, target):
    """True when ROM byte `at` is `call target` (CD lo hi)."""
    return ROM_BYTES[at:at + 3] == bytes((0xCD, target & 0xFF, target >> 8))


def check_gbdk_font():
    """lcd_veil_font_min replays GBDK 4.5.0's font_init and font_load minus
    their display_off calls. Pin the GBDK code it jumps into, so a GBDK
    update fails here rather than on screen."""
    off, tmode, tmode_out = addr("_display_off"), addr(".tmode"), addr(".tmode_out")
    font_init, font_load = addr("_font_init"), addr("font_load")
    assert home_call(font_load, off), "font_load no longer starts with call display_off"
    assert ROM_BYTES[font_init] == 0xC5 and home_call(font_init + 1, tmode), (
        "font_init no longer starts with push bc; call .tmode")
    # .tmode: di; if (LCDC & 0x80) { display_off; .remove_LCD(.drawing_lcd) }
    # .tmode_out; LCDC = (LCDC | 0x81) & 0xE7; ei; ret
    assert ROM_BYTES[tmode:tmode + 7] == bytes.fromhex("f3f040e6802809"), ".tmode prologue moved"
    assert home_call(tmode + 7, off), ".tmode lost its display_off"
    assert home_call(tmode + 13, addr(".remove_LCD")), ".tmode lost .remove_LCD"
    assert addr(".remove_LCD") == addr("_obj_band_remove_lcd_stub"), (
        ".remove_LCD is no longer the cart's stub: the shim would skip real work")
    assert home_call(tmode + 16, tmode_out), ".tmode no longer calls .tmode_out"
    assert ROM_BYTES[tmode + 19:tmode + 29] == bytes.fromhex("f040f681e6e7e040fbc9"), (
        ".tmode's LCDC tail changed")
    print("  GBDK font_init/font_load bytes match lcd_veil_font_min")


def page_snapshot(pb):
    banks = [bytes(vram_bank(pb, bank, 0x8000, 0xA000)) for bank in (0, 1)]
    return banks, pb.screen.ndarray[:, :, :3].copy()


def wait_page(pb, rec, page):
    for _ in range(240):
        rec.tick()
        if (pb.memory[SCREEN] == SCREEN_DIALOG and pb.memory[DIALOG_PAGE] == page
                and not pb.memory[VEIL] and pb.memory[0xFF40] & 0x80):
            break
    assert pb.memory[SCREEN] == SCREEN_DIALOG and pb.memory[DIALOG_PAGE] == page, (
        f"dialog page {page} never showed")
    rec.tick(12)
    return page_snapshot(pb)


def press(pb, rec, button):
    pb.button_press(button); rec.tick(6)
    pb.button_release(button)


def open_dialog(old_lcd_off):
    """Open the stage-1 wayfarer, turn to page two. Returns both pages."""
    pb, speaker = td.boot_waypoint(0)
    if old_lcd_off:
        # The old code: LCD off, the veil marked up so lcd_veil_up returns at
        # once; lcd_veil_down still commits the palettes and turns it on.
        def lcd_off(_):
            pb.memory[0xFF40] = pb.memory[0xFF40] & 0x7F
            pb.memory[VEIL] = 1
        pb.hook_register(VEIL_UP >> 16, VEIL_UP & 0xFFFF, lcd_off, None)
    x = pb.memory[speaker + 3] | pb.memory[speaker + 4] << 8
    y = pb.memory[speaker + 7] | pb.memory[speaker + 8] << 8
    td.put16(pb, PL + 9, x)
    td.put16(pb, PL + 11, max(0, y - 20))
    td.tick(pb, 4)
    td.wait_loop_live(pb)
    rec = Recorder(pb)
    press(pb, rec, "a")
    first = wait_page(pb, rec, 0)
    press(pb, rec, "a")
    second = wait_page(pb, rec, 1)
    return pb, rec, (first, second)


def dialog_arm():
    old_pb, old_rec, old_pages = open_dialog(old_lcd_off=True)
    old_pb.stop(save=False)
    assert old_rec.off > 0, "control: the hooked old path never switched the LCD off"
    pb, rec, pages = open_dialog(old_lcd_off=False)
    for page, ((vram, image), (old_vram, old_image)) in enumerate(zip(pages, old_pages)):
        for bank in (0, 1):
            diff = [hex(0x8000 + i) for i in range(0x2000)
                    if vram[bank][i] != old_vram[bank][i]]
            assert not diff, (f"page {page}: VRAM bank {bank} differs from the"
                              f" LCD-off paint at {diff[:8]} ({len(diff)} bytes)")
        assert (image == old_image).all(), f"page {page}: screen differs from the LCD-off paint"
    assert rec.off == 0, (f"dialog open/page: LCD was off for {rec.off} frames"
                          f" (control {old_rec.off})")
    print(f"  dialog open + page turn: 0 LCD-off frames (old path {old_rec.off}),"
          f" black {rec.longest_black}; both pages match the LCD-off paint")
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


def door_arm():
    """test_doors' compact east crossing into a court: the veiled rebuild."""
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
    assert pb.memory[0xFF40] & 0x02, "sprites stayed hidden after the door"
    assert_settled(pb, rec, "door")
    pb.stop(save=False)


def main():
    check_gbdk_font()
    pb = dialog_arm()
    portal_arm(pb)
    pb.stop(save=False)
    door_arm()
    print("[lcd-on] PASS dialog open, page turn and close, door and rift"
          " portal keep the LCD on")


if __name__ == "__main__":
    main()
