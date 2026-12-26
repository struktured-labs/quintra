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

Body pixels (#1649): every reaper pose is the same 20 OBJ tiles, so the
gallery kept Duskharrow's thin teleport wisp, a 20-tile sliver, and passed
it. It now counts drawn pixels and holds each panel to BODY_PIXEL_FLOOR.
Synthetic: a full 8x8 OBJ tile draws 64 pixels, a one-column tile 8,
colour 0 (transparent) none; a tile read from the wrong VRAM bank, an
OBJ under the HUD window, or off the LCD draws none; 8x16 OBJ read the tile
pair; stamped BG cells sum their tile data. Twenty full tiles clear the
floor, the same twenty drawn one column wide do not.

Live part (needs rom/working/quintra.gbc):
  * stages 7 and 8: at least 16 BG body tiles from the stamp alone;
  * all nine stages: at least 16 body tiles through the gallery's own
    body_tiles_in_frame and module_boxes (stage 3 after the pack fuses);
  * stage 6 (#1649): over the window, a standing reaper frame clears
    BODY_PIXEL_FLOOR and every wisp frame stays under it.

The still (#1692): chosen by what it shows, not by a fixed frame. Synthetic:
a held curtain wins; a short burst, a flash or tell, half a body, a notice
and a blinked-out hero do not. Live: all nine fights, entered seven frames
late, still give a steady still and a loop that moves.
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

    def obj(self, slot: int, tile: int, attr: int = 0, y: int = 40, x: int = 40) -> None:
        self.flat[0xFE00 + slot * 4] = y
        self.flat[0xFE00 + slot * 4 + 1] = x
        self.flat[0xFE00 + slot * 4 + 2] = tile
        self.flat[0xFE00 + slot * 4 + 3] = attr

    def tile_data(self, bank: int, addr: int, lo: int, hi: int) -> None:
        """Every row of the 8x8 tile at addr: bitplanes lo and hi."""
        for row in range(8):
            self.vram[bank][addr + 2 * row] = lo
            self.vram[bank][addr + 2 * row + 1] = hi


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


def pixels() -> None:
    floor = gallery.BODY_PIXEL_FLOOR
    header = (ROOT / "src/render/reaper_anim.h").read_text()
    import re
    fold = int(re.search(r"#define REAPER_POSE_FOLD\s+(\d+)", header).group(1))
    check(gallery.REAPER_POSE_FOLD == fold,
          f"the gallery's REAPER_POSE_FOLD matches reaper_anim.h ({fold})")
    mem = FakeMemory()
    mem.tile_data(1, 0x8000 + 40 * 16, 0xFF, 0xFF)       # full
    mem.tile_data(1, 0x8000 + 41 * 16, 0x01, 0x00)       # one column, colour 1
    mem.tile_data(1, 0x8000 + 42 * 16, 0x00, 0x80)       # one column, colour 2
    mem.obj(0, 40, 0x08)
    got = gallery.obj_body_pixels(mem)
    check(got == 64, f"a full bank-1 OBJ tile draws 64 pixels ({got})")
    mem.obj(0, 41, 0x08)
    check(gallery.obj_body_pixels(mem) == 8, "a one-column tile draws 8")
    mem.obj(0, 42, 0x08)
    check(gallery.obj_body_pixels(mem) == 8, "...on colour 2 as well")
    mem.obj(0, 43, 0x08)
    check(gallery.obj_body_pixels(mem) == 0, "a colour-0 (transparent) tile draws 0")
    mem.obj(0, 40, 0x00)
    check(gallery.obj_body_pixels(mem) == 0, "the same id from VRAM bank 0 draws 0")
    mem.obj(0, 40, 0x08, y=136 + 16)
    check(gallery.obj_body_pixels(mem) == 0, "an OBJ under the HUD window draws 0")
    mem.obj(0, 40, 0x08, y=136 + 12)
    got = gallery.obj_body_pixels(mem)
    check(got == 32, f"an OBJ half under the HUD draws its top half ({got})")
    mem.obj(0, 40, 0x08, x=4)
    got = gallery.obj_body_pixels(mem)
    check(got == 32, f"an OBJ half off the left edge draws its right half ({got})")
    # Bit 0 is the tile's rightmost column: half off the left edge it still
    # draws; half off the right edge it does not (pins bit -> x).
    mem.obj(0, 41, 0x08, x=4)
    got = gallery.obj_body_pixels(mem)
    check(got == 8, f"a right-column tile half off the left edge draws 8 ({got})")
    mem.obj(0, 41, 0x08, x=164)
    got = gallery.obj_body_pixels(mem)
    check(got == 0, f"...and 0 half off the right edge ({got})")
    mem.obj(0, 40, 0x08)
    mem.tile_data(1, 0x8000 + 41 * 16, 0xFF, 0x00)
    mem.flat[0xFF40] |= 0x04
    got = gallery.obj_body_pixels(mem)
    check(got == 128, f"8x16 OBJ read the tile pair 40/41 ({got})")
    mem.flat[0xFF40] &= ~0x04
    # The reaper: 20 tiles standing against the same 20 drawn one column wide.
    full, thin = FakeMemory(), FakeMemory()
    for slot in range(20):
        full.tile_data(1, 0x8000 + (40 + slot) * 16, 0xFF, 0xFF)
        thin.tile_data(1, 0x8000 + (40 + slot) * 16, 0x10, 0x00)
        for m in (full, thin):
            m.obj(slot, 40 + slot, 0x08, y=40 + (slot // 4) * 8, x=40 + (slot % 4) * 8)
    for m, want, what in ((full, True, "twenty full tiles"), (thin, False, "the same twenty, one column wide")):
        got = gallery.body_pixels_in_frame(m, TILEMAP, REACH, RUN_STATE)
        tiles = gallery.body_tiles_in_frame(m, TILEMAP, REACH, RUN_STATE)
        check(tiles == 20 and (got >= floor) == want,
              f"{what}: {tiles} tiles, {got} pixels {'>=' if want else '<'} floor {floor}")
    # Stamped BG cells sum their tile data. LCDC bit 4 clear (the fake's
    # 0xE3): ids 0..127 at 0x9000 + id * 16; set: unsigned 0x8000.
    mem = FakeMemory()
    golem(mem)
    for t in range(128):
        mem.tile_data(1, 0x9000 + t * 16, 0xF0, 0x00)
    got = gallery.engine_bg_body_tiles(mem, REACH, ROOM, True)
    check(got == 52 * 32, f"the Golem stamp's 52 half-filled cells draw {52 * 32} ({got})")
    # A signed id (>= 128) reads below 0x9000 under LCDC bit 4 clear.
    mem.cell(0, 0, 200, 0x08)
    mem.tile_data(1, 0x9000 + (200 - 256) * 16, 0xFF, 0xFF)
    got = gallery.bg_cell_pixels(mem, 0x9800)
    check(got == 64, f"tile id 200 reads 0x9000 - 56*16 (signed) ({got})")
    mem.flat[0xFF40] |= 0x10
    got = gallery.engine_bg_body_tiles(mem, REACH, ROOM, True)
    check(got == 0, f"...and 0 from 0x8000 once LCDC bit 4 is set (empty there) ({got})")
    for t in range(128):
        mem.tile_data(1, 0x8000 + t * 16, 0xFF, 0xFF)
    got = gallery.engine_bg_body_tiles(mem, REACH, ROOM, True)
    check(got == 52 * 64, f"...and {52 * 64} from full tiles at 0x8000 ({got})")


def stills() -> None:
    """#1692: the still is chosen by what it shows."""
    def frame(bullets=0, pixels=1000, look="own", clean=True, hero=True):
        return dict(pixels=pixels, look=look, bullets=bullets, clean=clean, hero=hero)
    quiet = [frame() for _ in range(40)]

    def chosen(at, width, **kind):
        watch = [dict(f) for f in quiet]
        for i in range(at, at + width):
            watch[i] = frame(**kind)
        return gallery.choose_still(watch)[:2]
    check(chosen(10, 11, bullets=9) == (14, 9), "a curtain held for 11 frames is the still")
    check(chosen(10, 5, bullets=9)[1] == 0, "a burst shorter than the hold is not")
    for what, kind in (("a flash or a tell", dict(look="grey")), ("half a body", dict(pixels=500)),
                       ("a notice or a veil", dict(clean=False))):
        at, worst = chosen(10, 11, bullets=9, **kind)
        check(worst == 0 and not 6 <= at <= 24, f"{what} is never the still, nor beside it ({at})")
    watch = [frame(bullets=9, hero=i == 22) if 10 <= i < 30 else frame() for i in range(40)]
    check(gallery.choose_still(watch)[:2] == (22, 9), "the hero is drawn in the still itself")

    # A boss's body throws even a safe hero clear (#1828), and a blow shakes
    # the room: neither, nor what follows them, is a clean frame.
    watch = [dict(frame(), jolt=i == 50) for i in range(50 + gallery.REST + 20)]
    clean = [f["clean"] for f in gallery.rested(watch)]
    check(all(clean[:50]) and not any(clean[50:50 + gallery.REST]) and all(clean[50 + gallery.REST:]),
          f"no still for {gallery.REST} frames after a throw or a blow")

    shadow = 0xC800
    mem = FakeMemory()
    mem.obj(0, 40, 0x0E)
    was = [gallery.body_look(mem, shadow, s) for s in ((5, 6), (5,), ())]
    mem.flat[shadow + 50] = 9
    now = [gallery.body_look(mem, shadow, s) for s in ((5, 6), (5,), ())]
    check([a == b for a, b in zip(was, now)] == [False, True, True],
          "a new colour in slot 6 is a new look, but not where that slot is an idle glow")
    check(6 not in gallery.LOOK_SLOTS[6], "the Sun Golem's glow (slot 6) is not his look")
    mem.obj(0, 40, 0x0A)
    check(gallery.body_look(mem, shadow, ()) != was[2], "a new OBJ palette on the body is a new look")

    hero = 0xC900
    mem = FakeMemory()
    mem.flat.update({hero + 9: 200, hero + 11: 47, 0xFF43: 64})
    check(not gallery.hero_drawn(mem, hero), "a blinked-out hero is not drawn")
    mem.obj(3, 5, 0x21, y=63, x=144)
    check(gallery.hero_drawn(mem, hero), "the hero is found on the screen of a scrolled room")
    mem.obj(3, 5, 0x21, y=63, x=60)
    check(not gallery.hero_drawn(mem, hero), "...and not somewhere else on it")
    mem.obj(3, 5, 0x22, y=63, x=144)
    check(not gallery.hero_drawn(mem, hero), "...nor in another palette")

    entities = 0xC100
    table = bytearray(gallery.ENT_SLOTS * gallery.ENT_BYTES)

    def shot(slot, x, y, flags=1):
        b = slot * gallery.ENT_BYTES
        table[b:b + 9] = bytes((1, flags, 0, x & 255, x >> 8, 0, 0, y, 0))
    shot(0, 200, 60)
    shot(1, 120, 60)
    shot(2, 210, 60, 0x11)
    shot(3, 190, 30)

    class Room(FakeMemory):
        def __getitem__(self, key):
            return table if isinstance(key, slice) else super().__getitem__(key)
    mem = Room()
    mem.flat[0xFF43] = 64
    got = gallery.curtain_out(mem, entities, [(120, 20, 140, 40)])
    check(got == [(140, 64), (60, 64)],
          f"bullets count on the screen of a scrolled room, off the body, never the hero's own ({got})")

    # The body's own parts, on the screen of a scrolled room: a live statue, a
    # module's box and a boss OBJ. A bullet still on any of them is not out.
    reach, scratch = 0xD000, 0xD000 + gallery.SCRATCH_GOLEM_OFFSET
    mem = Room()
    mem.flat.update({0xFF43: 64, 0xFF42: 8, scratch + gallery.GH_STATUE: gallery.GH_STATUE_UP,
                     scratch + gallery.GH_STATUE + 1: 7})
    for i, v in enumerate((10, 3, 4, 2)):
        mem.flat[scratch + gallery.GH_BOX + i] = v
    mem.obj(0, 50, 0, y=96, x=108)
    mem.obj(1, 5, 0, y=96, x=60)
    statue, module, tile = (16, 16, 48, 32), (80, 40, 96, 48), (100, 80, 108, 88)
    parts = gallery.body_parts(mem, reach, 7, [(18, 6, 2, 1)])
    check(sorted(parts) == [statue, module, tile], f"the body is its statue, its module and its OBJ ({parts})")
    check(sorted(gallery.body_parts(mem, reach, 8, [])) == [tile], "a statue of another room is no body")
    table[:] = bytes(len(table))
    for slot, (x, y) in enumerate(((30, 24), (88, 44), (104, 84), (60, 100))):
        shot(slot, x - 4 + 64, y - 4 + 8)
    check(gallery.curtain_out(mem, entities, parts) == [(60, 100)],
          "a bullet on any part of the body is not out yet")

    span = gallery.ANIMATION_FRAMES * gallery.ANIMATION_STRIDE
    loop = gallery.loop_frames(900, 0, 2300)
    check(loop[len(loop) // 2] == 900, "a loop has its still in the middle")
    check([gallery.loop_frames(at, 0, 2300)[0] for at in (10, 2299)] == [0, 2300 - span],
          "...and stays inside the watch")
    check(gallery.loop_frames(900, 2, 2300)[0] == gallery.FUSE_AT, "the Kiln King's starts at the fusion")


class Spot(tuple):
    """The hero's spot, as the facts keep it, with the bullets' own pixels as
    OAM had them at that moment."""


def spot_with_dots(mem, player):
    spot = Spot(REAL_SPOT(mem, player))
    spot.dots = set()
    for slot in range(40):
        y, x, tile, attr = (mem[0xFE00 + slot * 4 + i] for i in range(4))
        if not (y and x) or 40 <= tile < 88 or attr & 7 == 1:
            continue
        for row, mask in enumerate(gallery.tile_opaque_rows(mem, attr >> 3 & 1, 0x8000 + tile * 16)):
            py = y - 16 + (7 - row if attr & 0x40 else row)
            for bit in range(8):
                px = x - 8 + (bit if attr & 0x20 else 7 - bit)
                if mask >> bit & 1 and 8 <= px < 152 and 16 <= py < 120:
                    spot.dots.add((px, py))
    return spot


REAL_SPOT = gallery.hero_spot


def drawn_share(facts, images, frames) -> float:
    """Of the pixels bullets newly cover in each frame's facts, the share its
    picture has drawn. A picture one frame off still shows floor there."""
    drawn = total = 0
    for i in frames:
        new = facts[i]["at"].dots - facts[i - 1]["at"].dots
        floor = max(images[i].getcolors())[1]
        drawn += sum(images[i].getpixel(p) != floor for p in new)
        total += len(new)
    assert total > 100, f"only {total} new bullet pixels to look at"
    return drawn / total


def live_stills(rom, addrs) -> None:
    """Each fight entered seven frames late still gives a good still."""
    for stage, name in enumerate(gallery.NAMES):
        gallery.hero_spot = spot_with_dots if stage == 8 else REAL_SPOT
        try:
            facts, images = gallery.watch_boss(rom, addrs, stage, 7)
        finally:
            gallery.hero_spot = REAL_SPOT
        quiet = gallery.REST
        dirty = [f["clean"] for i, f in enumerate(facts)
                 if any(g["jolt"] for g in facts[max(0, i - quiet + 1):i + 1])]
        check(not any(dirty), f"stage {stage + 1} {name}: no clean frame after a jolt ({len(dirty)} looked at)")
        try:
            at = gallery.pick(facts, stage)
        except AssertionError as e:
            check(False, f"stage {stage + 1}: {e}")
            continue
        near = facts[at - gallery.HOLD:at + gallery.HOLD + 1]
        check(all(f["clean"] and f["look"] == facts[at]["look"]
                  and f["bullets"] >= gallery.GOOD_CURTAIN for f in near) and facts[at]["hero"],
              f"stage {stage + 1} {name}: a steady still at frame {at}")
        check(not any(f["jolt"] for f in facts[max(0, at - gallery.REST + 1):at + gallery.HOLD + 1]),
              f"stage {stage + 1} {name}: nobody has just been thrown or struck")
        check(len(facts[at]["look"][1]) == 8 * len(gallery.LOOK_SLOTS.get(stage, ())),
              f"stage {stage + 1} {name}: its look has the colours of its BG slots")
        if stage == 8:
            right = drawn_share(facts, images, range(at - 40, at + 40))
            early = drawn_share(facts, images[1:], range(at - 40, at + 40))
            late = drawn_share(facts, images[:1] + images, range(at - 40, at + 40))
            check(right > 0.95 > max(early, late),
                  f"the picture and its facts are of one frame ({right:.2f}; one off: {early:.2f}, {late:.2f})")
        # The hero's own sprite stands where OAM said, in colours the empty
        # floor does not have.
        x, y = facts[at]["at"]
        spot = images[at].crop((x, y, x + 16, y + 16)).getcolors()
        check(len(spot) >= 4, f"stage {stage + 1} {name}: the hero is on the picture ({len(spot)} colours)")
        loop = [images[f].tobytes() for f in gallery.loop_frames(at, stage, len(images))]
        check(len(loop) == gallery.ANIMATION_FRAMES and len(set(loop)) > 8,
              f"stage {stage + 1} {name}: its loop moves ({len(set(loop))} of {len(loop)} differ)")


def live_all(rom, addrs) -> None:
    from make_stage_states import advance_to_boss, advance_to_sanctuary, boot_to_stage
    tilemap, entities, player = (addrs["_room_tilemap"], addrs["_entities"],
                                 addrs["_player"])
    reach = gallery.symbol_address(rom, "_reach_queue")
    run_state = gallery.symbol_address(rom, "_run_state")
    phase = gallery.symbol_address(rom, "_cinder_phase")
    reaper = gallery.symbol_address(rom, "_reaper_loaded")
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
            standing = wisp = 0
            shown_pose = shown_px = None
            # Two seconds from the door; the stills are live_stills()'s.
            for frame in range(240 if stage == 2 else 121):
                pyboy.memory[player + 15] = 255
                if stage == 2 and frame == 10:
                    # Cross the pack's half-HP line: the husks fuse and the
                    # Kiln King rises 64 ticks later.
                    pyboy.memory[core + 14] = max(
                        1, (pyboy.memory[core + 23] >> 1) - 8)
                pyboy.tick()
                if stage == 5:
                    # Each sample pairs a pose with its own pixels; it is
                    # classified on the next pass (the last sample is not).
                    if shown_pose is not None:
                        if shown_pose >= gallery.REAPER_POSE_FOLD + 1:
                            wisp = max(wisp, shown_px)
                        elif shown_pose < gallery.REAPER_POSE_FOLD:
                            standing = max(standing, shown_px)
                    shown_pose = pyboy.memory[reaper]
                    shown_px = gallery.body_pixels_in_frame(
                        pyboy.memory, tilemap, reach, run_state)
                if stage == 2 and pyboy.memory[phase] != 2:
                    continue
                best = max(best, gallery.body_tiles_in_frame(
                    pyboy.memory, tilemap, reach, run_state,
                    gallery.module_boxes(pyboy.memory, syms, stage)))
            if stage == 1:
                # Briar's head alone: her hedge is not boss-atlas tiles.
                check(best > 0, f"stage 2 {name}: {best} body tiles (> 0)")
                continue
            check(best >= 16, f"stage {stage + 1} {name}: {best} body tiles "
                  "in frame (>= 16)")
            if stage == 5:
                floor = gallery.BODY_PIXEL_FLOOR
                check(standing >= floor, f"stage 6 {name}: a standing reaper "
                      f"draws {standing} body pixels (>= {floor})")
                check(0 < wisp < floor, f"stage 6 {name}: its wisp draws at most "
                      f"{wisp} (0 < wisp < {floor}): the floor fails a sliver")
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
    live_stills(rom, addrs)


def main() -> int:
    synthetic()
    bar_v2()
    pixels()
    stills()
    live()
    print(f"{'FAIL' if failures else 'PASS'} test_boss_gallery_body_count "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
