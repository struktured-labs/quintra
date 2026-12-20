#!/usr/bin/env python3
"""The boss gallery counts a huge Colossus body stamped on the BG map (#1471).

capture_boss_gallery.py (make verify, after capture_media) asserts that each
stage's panel shows at least 16 Colossus body tiles. It counted only Colossus
cells 55..63 in the WRAM room tilemap plus boss OBJ tiles 40..87. The huge
bodies (golem_huge.c's Sun Golem, hydra_huge.c's Blood Hydra, and Harkstone
on #1464) are stamped straight into the hardware BG map with set_bkg_tiles:
VRAM bank-1 tiles 40..54, 9..20, 55..63, attributes with the bank-1 bit, in
the box gh_box_x/y/w/h (SCRATCH_GOLEM[15..18]). On main 24e0d414c the gallery
stopped at stage 7 with 8 tiles (the Golem's fists).

Synthetic part (no ROM): a fake memory holding a body only on the BG map.
  * the Golem's real stamp (box 10,1 8x8, 52 bank-1 cells, as probed live)
    counts 52 + its OBJ; the legacy count alone sees only the OBJ;
  * a body only in the room tilemap (55..63, as the Crystal Colossus is
    drawn) still counts, through the legacy path;
  * controls: bank-0 cells in the box, bank-1 cells outside the box,
    bank-1 cells of a non-body id, cells scrolled off the LCD or under the
    full-width HUD window, and an unset (0x0) or garbage box all count 0;
  * the other BG map (LCDC bit 3) is the one read when it is shown.

Bar-v2 bodies (#1637): the Kiln King, the Frost Wyrm and Bogheart draw
their own bodies in bank-1 BG tiles on palettes 5 and 6, in a box their
module publishes (kiln_tx/ty 8x6, wy_tx/ty 10x6, Bogheart fixed at 9,2
10x7). Synthetic: such a body counts through module_bg_body_tiles; the same
cells on another palette, outside the box, or with no box count 0.

Live part (needs rom/working/quintra.gbc):
  * stages 7 and 8: at least 16 BG body tiles from the stamp alone;
  * all nine stages: at least 16 body tiles through the gallery's own
    body_tiles_in_frame and module_boxes (stage 3 after the pack fuses).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_boss_gallery as gallery  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
TILEMAP, REACH, RUN_STATE = 0xC5BD, 0xCD41, 0xC4CC
ROOM = 125                          # run_state.room_counter of the arena
SCRATCH = REACH + gallery.SCRATCH_GOLEM_OFFSET
BOX = SCRATCH + gallery.GH_BOX
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


class FakeMemory:
    """pyboy.memory's two forms: mem[addr] and mem[vram_bank, addr]."""

    def __init__(self) -> None:
        self.flat: dict[int, int] = {0xFF40: 0xE3, 0xFF4A: 136, 0xFF4B: 7,
                                     RUN_STATE + 1: ROOM}
        self.vram = ({}, {})

    def __getitem__(self, key):
        if isinstance(key, tuple):
            return self.vram[key[0]].get(key[1], 0)
        return self.flat.get(key, 0)

    def box(self, x: int, y: int, w: int, h: int, live=True) -> None:
        for i, v in enumerate((x, y, w, h)):
            self.flat[BOX + i] = v
        self.flat[SCRATCH + gallery.GH_STATUE] = (
            gallery.GH_STATUE_UP if live else 0)
        self.flat[SCRATCH + gallery.GH_STATUE + 1] = ROOM

    def cell(self, x: int, y: int, tile: int, attr: int, base=0x9800) -> None:
        self.vram[0][base + y * 32 + x] = tile
        self.vram[1][base + y * 32 + x] = attr

    def obj(self, slot: int, tile: int) -> None:
        self.flat[0xFE00 + slot * 4] = 40
        self.flat[0xFE00 + slot * 4 + 1] = 40
        self.flat[0xFE00 + slot * 4 + 2] = tile


GOLEM_ROWS = ("..BBBB..", "..BBBB..", "BBBBBBBB", "BBBBBBBB",
              "BBBBBBBB", "BBBBBBBB", ".BBBBBB.", ".BBBBBB.")


def golem(mem: FakeMemory, x0=10, y0=1, base=0x9800) -> None:
    mem.box(x0, y0, 8, 8)
    ids = [*range(40, 55), *range(9, 21), *range(55, 64)]
    k = 0
    for y, row in enumerate(GOLEM_ROWS):
        for x, c in enumerate(row):
            if c == "B":
                mem.cell(x0 + x, y0 + y, ids[k % len(ids)], 0x08 | 5, base)
                k += 1


def count(mem: FakeMemory) -> int:
    return gallery.body_tiles_in_frame(mem, TILEMAP, REACH, RUN_STATE)


def synthetic() -> None:
    mem = FakeMemory()
    golem(mem)
    for slot in range(8):
        mem.obj(slot, 64 + slot)
    legacy = (gallery.legacy_bg_body_tiles(mem, TILEMAP)
              + gallery.obj_body_tiles(mem))
    check(legacy == 8, f"the legacy count sees only the 8 OBJ tiles ({legacy})")
    check(legacy < 16, "...which fails the gallery's 16-tile floor")
    got = count(mem)
    check(got == 60, f"the stamped Golem counts 52 BG + 8 OBJ = 60 ({got})")

    mem = FakeMemory()
    for i in range(20):
        mem.flat[TILEMAP + 40 + i] = 55 + (i % 9)
    got = count(mem)
    check(got == 20, f"a room-tilemap body (55..63) still counts ({got})")

    mem = FakeMemory()
    golem(mem)
    for y in range(1, 9):
        for x in range(10, 18):
            a = 0x9800 + y * 32 + x
            mem.vram[1][a] = mem.vram[1].get(a, 0) & ~0x08
    check(count(mem) == 0, "bank-0 cells inside the box count 0")

    mem = FakeMemory()
    golem(mem)
    mem.box(0, 12, 8, 4)
    check(count(mem) == 0, "bank-1 body cells outside the box count 0")

    mem = FakeMemory()
    golem(mem)
    for y in range(1, 9):
        for x in range(10, 18):
            if mem.vram[1].get(0x9800 + y * 32 + x, 0) & 0x08:
                mem.vram[0][0x9800 + y * 32 + x] = 100
    check(count(mem) == 0, "bank-1 cells of a non-body tile id count 0")

    mem = FakeMemory()
    golem(mem, x0=22)                   # x 22..29: past the 20-cell view
    check(count(mem) == 0, "a body scrolled off the LCD counts 0")
    mem.flat[0xFF43] = 22 * 8           # SCX brings it into view
    check(count(mem) == 52, f"...and 52 once SCX shows it ({count(mem)})")

    mem = FakeMemory()
    golem(mem, y0=17)                   # rows 17..24: under the HUD (WY 136)
    check(count(mem) == 0, "a body under the full-width HUD window counts 0")

    mem = FakeMemory()
    golem(mem)
    mem.box(0, 0, 0, 0)
    check(count(mem) == 0, "an unset box counts 0")
    mem.box(30, 1, 8, 8)
    check(count(mem) == 0, "a box past the 32-cell map counts 0")

    # The scratch is the room traps' state in other rooms: an in-bounds box
    # left behind there must not count without the live statue flag.
    mem = FakeMemory()
    golem(mem)
    mem.flat[SCRATCH + gallery.GH_STATUE] = 0x00
    check(count(mem) == 0, "an in-bounds box without gh_statue up counts 0")
    mem.flat[SCRATCH + gallery.GH_STATUE] = gallery.GH_STATUE_UP
    mem.flat[SCRATCH + gallery.GH_STATUE + 1] = ROOM - 1
    check(count(mem) == 0, "a statue raised for another room counts 0")

    mem = FakeMemory()
    golem(mem, base=0x9C00)
    check(count(mem) == 0, "a body on the hidden 0x9C00 map counts 0")
    mem.flat[0xFF40] |= 0x08
    check(count(mem) == 52, f"...and 52 when LCDC shows that map ({count(mem)})")


def bar_v2() -> None:
    mem = FakeMemory()
    for y in range(2, 9):
        for x in range(9, 19):
            mem.cell(x, y, 100 + x, 0x08 | (6 if y == 5 else 5))
    box = [(9, 2, 10, 7)]
    got = gallery.module_bg_body_tiles(mem, box)
    check(got == 70, f"a bar-v2 body (10x7, palettes 5/6) counts 70 ({got})")
    check(count(mem) == 0, "...which no other count sees")
    got = gallery.body_tiles_in_frame(mem, TILEMAP, REACH, RUN_STATE, box)
    check(got == 70, f"body_tiles_in_frame counts it with its box ({got})")
    check(gallery.module_bg_body_tiles(mem, []) == 0, "no box counts 0")
    check(gallery.module_bg_body_tiles(mem, [(0, 10, 10, 7)]) == 0,
          "bank-1 palette-5 cells outside the box count 0")
    for y in range(2, 9):
        for x in range(9, 19):
            mem.vram[1][0x9800 + y * 32 + x] = 0x08 | 2
    check(gallery.module_bg_body_tiles(mem, box) == 0,
          "bank-1 cells on another palette (floor, doom paint) count 0")
    for y in range(2, 9):
        for x in range(9, 19):
            mem.vram[1][0x9800 + y * 32 + x] = 5
    check(gallery.module_bg_body_tiles(mem, box) == 0,
          "bank-0 cells inside the box count 0")


def live_all(rom, addrs) -> None:
    from make_stage_states import advance_to_boss, advance_to_sanctuary, boot_to_stage
    tilemap, entities, player = (addrs["_room_tilemap"], addrs["_entities"],
                                 addrs["_player"])
    reach = gallery.symbol_address(rom, "_reach_queue")
    run_state = gallery.symbol_address(rom, "_run_state")
    phase = gallery.symbol_address(rom, "_cinder_phase")
    syms = {n: gallery.symbol_address(rom, n) for n in (
        "_kiln_on", "_kiln_dead", "_kiln_tx", "_kiln_ty", "_wy_dead",
        "_wy_sunk", "_wy_tx", "_wy_ty", "_bog_dead")}
    for stage, name in enumerate(gallery.NAMES):
        pyboy, _, _ = boot_to_stage(rom, addrs, stage, "normal", 0)
        try:
            advance_to_sanctuary(pyboy, addrs, stage)
            advance_to_boss(pyboy, addrs, stage)
            core = next((entities + k * 28 for k in range(32)
                         if pyboy.memory[entities + k * 28] == 2
                         and pyboy.memory[entities + k * 28 + 1] & 1
                         and pyboy.memory[entities + k * 28 + 20] & 1), None)
            if core is None:
                check(False, f"stage {stage + 1} {name}: no live weak point")
                continue
            best = 0
            # The gallery's own window: 121 frames (stage 3 at two ticks each).
            for frame in range(240 if stage == 2 else 121):
                pyboy.memory[player + 15] = 255
                if stage == 2 and frame == 10:
                    # Cross the pack's half-HP line: the husks fuse and the
                    # Kiln King rises 64 ticks later (the gallery's staging).
                    pyboy.memory[core + 14] = max(
                        1, (pyboy.memory[core + 23] >> 1) - 8)
                pyboy.tick()
                if stage == 2 and pyboy.memory[phase] != 2:
                    continue
                best = max(best, gallery.body_tiles_in_frame(
                    pyboy.memory, tilemap, reach, run_state,
                    gallery.module_boxes(pyboy.memory, syms, stage)))
            if stage == 1:
                # Briar grows its crown meal by meal; the gallery stages it.
                check(best > 0, f"stage 2 {name}: {best} body tiles (> 0)")
                continue
            check(best >= 16, f"stage {stage + 1} {name}: {best} body tiles "
                  "in frame (>= 16)")
        finally:
            pyboy.stop(save=False)


def live() -> None:
    if not ROM.exists():
        print("  skip live part: no rom/working/quintra.gbc")
        return
    from make_stage_states import (advance_to_boss, advance_to_sanctuary,
                                   boot_to_stage, select_rom_topology,
                                   symbol_addresses)
    rom = ROM.resolve()
    select_rom_topology(rom)
    addrs = symbol_addresses(rom)
    reach = gallery.symbol_address(rom, "_reach_queue")
    run_state = gallery.symbol_address(rom, "_run_state")
    for stage, name in ((6, "Sun Golem"), (7, "Blood Hydra")):
        pyboy, _, _ = boot_to_stage(rom, addrs, stage, "normal", 0)
        try:
            advance_to_sanctuary(pyboy, addrs, stage)
            advance_to_boss(pyboy, addrs, stage)
            best = 0
            for _ in range(30):
                pyboy.tick()
                best = max(best, gallery.engine_bg_body_tiles(
                    pyboy.memory, reach, pyboy.memory[run_state + 1]))
            check(best >= 16, f"stage {stage + 1} {name}: {best} stamped BG "
                  "body tiles in frame (>= 16)")
        finally:
            pyboy.stop(save=False)
    live_all(rom, addrs)


def main() -> int:
    synthetic()
    bar_v2()
    live()
    print(f"{'FAIL' if failures else 'PASS'} test_boss_gallery_body_count "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
