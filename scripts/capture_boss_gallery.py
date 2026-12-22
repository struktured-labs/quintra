#!/usr/bin/env python3
"""Render static and animated galleries from live Normal stage bosses."""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw

from make_stage_states import (
    advance_to_boss, advance_to_sanctuary, boot_to_stage, symbol_addresses,
    select_rom_topology,
)


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROM = ROOT / "rom/working/quintra.gbc"
DEFAULT_OUT = ROOT / "docs/media/boss-gallery.png"
DEFAULT_ANIMATED_OUT = ROOT / "docs/media/boss-gallery.gif"
# The Colossi's in-game names (boss_card_name, lore_text.c). Bogheart
# replaced the Mire Heart (#1575), Harkstone the Crystal Colossus (#1445),
# Rimeweaver the Frost Spider, Duskharrow the Shadow Reaper (#1582) and The
# Unnamer the Void Lord.
NAMES = (
    "HARKSTONE", "BRIAR CROWN", "KILNBACK > KILN KING",
    "RIMEWEAVER", "BOGHEART", "DUSKHARROW",
    "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER",
)
ROOM_TILES = 20 * 17
ANIMATION_STRIDE = 8
ANIMATION_FRAMES = 16
ANIMATION_FRAME_MS = 120


def digest(image: Image.Image) -> str:
    return hashlib.sha256(image.tobytes()).hexdigest()


def symbol_address(rom: Path, name: str) -> int:
    """Read one auxiliary symbol not needed by the checkpoint builder."""
    noi = rom.with_suffix(".noi")
    match = re.search(
        rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", noi.read_text())
    if not match:
        raise RuntimeError(f"missing ROM symbol {name} in {noi}")
    return int(match.group(1), 16)


# A huge Colossus body (the Golem, the Hydra's coil, Harkstone) is stamped
# straight into the hardware BG map with set_bkg_tiles: VRAM bank-1 tiles in
# the order 40..54, 9..20, 55..63, map attributes with the bank-1 bit, and
# its tile box published in gh_box_x/y/w/h (SCRATCH_GOLEM[15..18],
# src/game/golem_huge.h). It never reaches room_tilemap, so the legacy count
# saw only the Hydra's heads (#1471).
SCRATCH_GOLEM_OFFSET = 646          # SCRATCH_GOLEM = reach_queue + 646
GH_STATUE = 12                      # gh_statue; gh_statue_room follows
GH_STATUE_UP = 0xA5                 # raised by the arena draw that found it
GH_BOX = 15                         # gh_box_x, _y, _w, _h follow
HUGE_BODY_IDS = frozenset(range(40, 64)) | frozenset(range(9, 21))
ATTR_VRAM_BANK1 = 0x08


def legacy_bg_body_tiles(mem, tilemap: int) -> int:
    """Colossus BG cells (55..63) in the WRAM room tilemap."""
    return sum(55 <= mem[tilemap + index] <= 63 for index in range(ROOM_TILES))


def obj_body_tiles(mem) -> int:
    """On-screen boss-atlas OBJ tiles (40..87, either VRAM bank)."""
    return sum(
        1 for slot in range(40)
        if mem[0xFE00 + slot * 4] and mem[0xFE00 + slot * 4 + 1]
        and 40 <= mem[0xFE00 + slot * 4 + 2] < 88)


def visible_map_cells(mem) -> set[tuple[int, int]]:
    """Background-map cells (x, y) any pixel of which is on the LCD."""
    scx, scy = mem[0xFF43], mem[0xFF42]
    bottom = 143
    lcdc, wy, wx = mem[0xFF40], mem[0xFF4A], mem[0xFF4B]
    if lcdc & 0x20 and wy < 144 and wx <= 7:
        bottom = wy - 1             # a full-width window (the HUD) covers it
    rows = {((scy + py) >> 3) & 31 for py in range(0, bottom + 1)}
    cols = {((scx + px) >> 3) & 31 for px in range(160)}
    return {(x, y) for y in rows for x in cols}


def engine_bg_body_tiles(mem, reach_queue: int, room_counter: int,
                         pixels: bool = False) -> int:
    """Huge-body cells inside gh_box on the shown BG map (#1471).

    SCRATCH_GOLEM is shared scratch (the room traps' state in other rooms),
    valid only while a huge Colossus lives: read the box only when gh_statue
    is up for this very room, as the cart's own checks do (HK_LIVE et al).
    With pixels, the sum of the cells' drawn pixels instead (#1649).
    """
    scratch = reach_queue + SCRATCH_GOLEM_OFFSET
    if (mem[scratch + GH_STATUE] != GH_STATUE_UP
            or mem[scratch + GH_STATUE + 1] != room_counter):
        return 0
    box = scratch + GH_BOX
    bx, by, bw, bh = (mem[box + i] for i in range(4))
    if not (0 < bw <= 32 and 0 < bh <= 32 and bx + bw <= 32 and by + bh <= 32):
        return 0
    base = 0x9C00 if mem[0xFF40] & 0x08 else 0x9800
    shown = visible_map_cells(mem)
    count = 0
    for y in range(by, by + bh):
        for x in range(bx, bx + bw):
            cell = base + y * 32 + x
            if ((x, y) in shown and mem[1, cell] & ATTR_VRAM_BANK1
                    and mem[0, cell] in HUGE_BODY_IDS):
                count += bg_cell_pixels(mem, cell) if pixels else 1
    return count


# The bar-v2 Colossi (#1637): the Kiln King (kiln.c, 8x6 at kiln_tx/ty),
# the Frost Wyrm (frost_wyrm.c, 10x6 at wy_tx/ty) and Bogheart (bogheart.c,
# 10x7 fixed at 9,2) draw their own bodies in BG tiles they upload to VRAM
# bank 1, with palettes 5 (body) and 6 (glow, core, head). None of them is
# the huge-body stamp, so neither count above saw them.
MODULE_BODY_PALETTES = frozenset((5, 6))


def module_bg_body_tiles(mem, boxes, pixels: bool = False) -> int:
    """Bank-1, palette 5/6 cells inside the given body boxes on the shown
    BG map. A box comes from the live module's own symbols (module_boxes).
    With pixels, the sum of the cells' drawn pixels instead (#1649)."""
    base = 0x9C00 if mem[0xFF40] & 0x08 else 0x9800
    shown = visible_map_cells(mem)
    count = 0
    for bx, by, bw, bh in boxes:
        if not (0 < bw <= 32 and 0 < bh <= 32):
            continue
        for y in range(by, by + bh):
            for x in range(bx, bx + bw):
                key = (x & 31, y & 31)
                attr = mem[1, base + key[1] * 32 + key[0]]
                if (key in shown and attr & ATTR_VRAM_BANK1
                        and attr & 7 in MODULE_BODY_PALETTES):
                    count += (bg_cell_pixels(mem, base + key[1] * 32 + key[0])
                              if pixels else 1)
    return count


def module_boxes(mem, syms: dict[str, int], stage: int) -> list:
    """The body box of stage's bar-v2 Colossus while it stands, else []."""
    if stage == 2 and mem[syms["_kiln_on"]] and not mem[syms["_kiln_dead"]]:
        return [(mem[syms["_kiln_tx"]], mem[syms["_kiln_ty"]], 8, 6)]
    if stage == 3 and not mem[syms["_wy_dead"]] and not mem[syms["_wy_sunk"]]:
        return [(mem[syms["_wy_tx"]], mem[syms["_wy_ty"]], 10, 6)]
    if stage == 4 and not mem[syms["_bog_dead"]]:
        return [(9, 2, 10, 7)]
    return []


def body_tiles_in_frame(mem, tilemap: int, reach_queue: int,
                        run_state: int, boxes=()) -> int:
    """Colossus body tiles the next frame shows: BG (whichever source draws
    it: the WRAM room tilemap, the huge-body stamp or a bar-v2 module's own
    body in boxes) plus boss OBJ."""
    return (max(legacy_bg_body_tiles(mem, tilemap),
                engine_bg_body_tiles(mem, reach_queue, mem[run_state + 1]),
                module_bg_body_tiles(mem, boxes))
            + obj_body_tiles(mem))


# Body pixels (#1649). Every reaper pose is the same 20 OBJ tiles (bank-1
# 40..59), so a tile count cannot tell the standing reaper from its thin
# teleport wisp: the gallery kept a wisp, a 20-tile sliver. Pixels can: the
# panel is the frame with the most drawn body pixels, and each must clear
# BODY_PIXEL_FLOOR.
TILE_BYTES = 16
# Measured on #1650's ROM over the reaper's live window: its wisp draws at
# most 152 body pixels, its fold 435, its standing poses up to 766. The nine
# panels draw 487 (Briar's coil) to 2962 (the Sun Golem).
BODY_PIXEL_FLOOR = 300
REAPER_POSE_FOLD = 4             # reaper_anim.h: fold and wisp are the warp


def tile_opaque_rows(mem, bank: int, addr: int) -> list[int]:
    """Per row, the mask of the tile's pixels whose colour index is not 0."""
    return [mem[bank, addr + 2 * row] | mem[bank, addr + 2 * row + 1]
            for row in range(8)]


def obj_body_pixels(mem) -> int:
    """Drawn pixels of on-screen boss-atlas OBJ (tiles 40..87): colour
    index != 0 (OBJ colour 0 is transparent), clipped to the LCD above the
    HUD window. 8x16 OBJ (LCDC bit 2) read the tile pair."""
    lcdc, wy, wx = mem[0xFF40], mem[0xFF4A], mem[0xFF4B]
    bottom = wy if (lcdc & 0x20 and wy < 144 and wx <= 7) else 144
    tall = bool(lcdc & 0x04)
    count = 0
    for slot in range(40):
        oam = 0xFE00 + slot * 4
        y, x, tile, attr = (mem[oam + i] for i in range(4))
        if not (y and x and 40 <= tile < 88):
            continue
        sx, sy = x - 8, y - 16
        bank = 1 if attr & ATTR_VRAM_BANK1 else 0
        tiles = (tile & 0xFE, tile | 1) if tall else (tile,)
        for half, t in enumerate(tiles):
            for row, mask in enumerate(tile_opaque_rows(mem, bank, 0x8000 + t * TILE_BYTES)):
                py = sy + half * 8 + row
                if not (0 <= py < bottom) or not mask:
                    continue
                for bit in range(8):
                    if mask >> bit & 1 and 0 <= sx + 7 - bit < 160:
                        count += 1
    return count


def bg_cell_pixels(mem, cell: int) -> int:
    """Pixels of a BG map cell whose colour index is not 0 (the body, not
    its clear background), from the tile data its attribute's bank holds."""
    tile, attr = mem[0, cell], mem[1, cell]
    bank = 1 if attr & ATTR_VRAM_BANK1 else 0
    if mem[0xFF40] & 0x10:
        addr = 0x8000 + tile * TILE_BYTES
    else:
        addr = 0x9000 + (tile - 256 if tile > 127 else tile) * TILE_BYTES
    return sum(bin(mask).count("1") for mask in tile_opaque_rows(mem, bank, addr))


def body_pixels_in_frame(mem, tilemap: int, reach_queue: int,
                         run_state: int, boxes=()) -> int:
    """Colossus body pixels the next frame shows, from the same sources as
    body_tiles_in_frame. A legacy room-tilemap body (cells 55..63 in WRAM,
    with no VRAM cell to decode) counts as whole cells, whether on screen
    or not: it bypasses the pixel decoder, as the tile count did."""
    return (max(legacy_bg_body_tiles(mem, tilemap) * 64,
                engine_bg_body_tiles(mem, reach_queue, mem[run_state + 1], True),
                module_bg_body_tiles(mem, boxes, True))
            + obj_body_pixels(mem))


def gallery_canvas(panels: list[Image.Image]) -> Image.Image:
    """Compose nine native LCD frames with labels in a stable 3x3 atlas."""
    label_h = 16
    canvas = Image.new("RGB", (160 * 3, (144 + label_h) * 3), (2, 4, 8))
    draw = ImageDraw.Draw(canvas)
    for index, (name, panel) in enumerate(zip(NAMES, panels)):
        x = (index % 3) * 160
        y = (index // 3) * (144 + label_h)
        canvas.paste(panel, (x, y))
        draw.rectangle((x, y + 144, x + 159, y + 159), fill=(2, 4, 8))
        draw.text((x + 4, y + 147), f"{index + 1} {name}",
                  fill=(240, 244, 224))
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--animated-out", type=Path,
                        default=DEFAULT_ANIMATED_OUT)
    args = parser.parse_args()
    args.rom = args.rom.resolve()
    select_rom_topology(args.rom)
    addrs = symbol_addresses(args.rom)
    tilemap = addrs["_room_tilemap"]
    entities = addrs["_entities"]
    player = addrs["_player"]
    screen = addrs["_loop_current_screen"]
    reach_queue = symbol_address(args.rom, "_reach_queue")
    run_state = symbol_address(args.rom, "_run_state")
    frame_counter = symbol_address(args.rom, "_loop_frame_counter")
    serpent_tail_visible = symbol_address(args.rom, "_serpent_tail_visible")
    cinder_phase = symbol_address(args.rom, "_cinder_phase")
    cinder_timer = symbol_address(args.rom, "_cinder_timer")
    reaper_loaded = symbol_address(args.rom, "_reaper_loaded")
    module_syms = {name: symbol_address(args.rom, name) for name in (
        "_kiln_on", "_kiln_dead", "_kiln_tx", "_kiln_ty", "_wy_dead",
        "_wy_sunk", "_wy_tx", "_wy_ty", "_bog_dead")}

    panels: list[Image.Image] = []
    animated_panels: list[list[Image.Image]] = []
    counts: list[int] = []
    pixel_counts: list[int] = []
    for stage, name in enumerate(NAMES):
        pyboy, _, _ = boot_to_stage(args.rom, addrs, stage, "normal", 0)
        try:
            advance_to_sanctuary(pyboy, addrs, stage)
            advance_to_boss(pyboy, addrs, stage)
            giants = [entities + slot * 28 for slot in range(32)
                      if pyboy.memory[entities + slot * 28] == 2
                      and pyboy.memory[entities + slot * 28 + 1] & 1
                      and pyboy.memory[entities + slot * 28 + 20] & 1]
            assert len(giants) == 1, \
                f"stage {stage + 1} gallery expected one live weak point"
            assert pyboy.memory[giants[0] + 19] == stage, \
                f"stage {stage + 1} gallery loaded the wrong boss pattern"
            body_tiles = 0
            body_pixels = 0
            selected_frame = 0
            selected_core = (0, 0)
            image = pyboy.screen.image.convert("RGB").copy()
            stage_animation: list[Image.Image] = []
            # Several bodies animate their footprint. In particular, Mire
            # deliberately clenches at 64x48 before expanding to 96x64; a
            # single entry-frame capture falsely presented it as the roster's
            # one small boss. Sample two seconds and retain the live frame
            # with the largest Colossus body on screen.
            measured = (0, 0, False, (0, 0))
            for frame in range(121):
                assert pyboy.memory[screen] == 5, \
                    f"stage {stage + 1} left its live boss room during capture"
                if stage == 2:
                    # A full fair fight takes far longer than a gallery loop.
                    # Cross the real half-health threshold after five sampled
                    # pack frames, then let the cartridge execute its complete
                    # five-husk convergence and the Kiln King rising from it.
                    pyboy.memory[player + 15] = 255
                    if frame == 40:
                        # Just under the latched max HP's midpoint (ai_data[6]):
                        # Normal and Easy differ (#579), 120 assumed 240.
                        pyboy.memory[giants[0] + 14] = max(
                            1, (pyboy.memory[giants[0] + 23] >> 1) - 8)
                if frame % ANIMATION_STRIDE == 0:
                    stage_animation.append(
                        pyboy.screen.image.convert("RGB").copy())
                # A Colossus body is drawn as a BG projection (Colossus BG
                # tiles 55..63), as boss-atlas OBJ tiles (40..87, either VRAM
                # bank: Crystal is 16 bank-0 tiles, the large bodies 24
                # bank-1 tiles), or both. Count whichever is in frame (#659);
                # the old check assumed a BG body for every stage but 2-3.
                boxes = module_boxes(pyboy.memory, module_syms, stage)
                current_tiles = body_tiles_in_frame(
                    pyboy.memory, tilemap, reach_queue, run_state, boxes)
                current_pixels = body_pixels_in_frame(
                    pyboy.memory, tilemap, reach_queue, run_state, boxes)
                if stage == 2 and pyboy.memory[cinder_phase] != 2:
                    # Select the Kiln King, risen from the fused pack, for
                    # the static panel.
                    current_tiles = current_pixels = 0
                # #1649: the teleport tell and arrival (fold, wisp) are the
                # reaper's own 20 tiles drawn thin. Keep the still to a
                # standing pose; the animation keeps the warp. The fold (435
                # pixels) clears BODY_PIXEL_FLOOR: this gate, not the floor,
                # keeps it out. A pose's tiles are uploaded in the boss tick,
                # so the screen can already show the next pose: accept a
                # frame only when both its own sample and the next one stand.
                standing = (stage != 5
                            or pyboy.memory[reaper_loaded] < REAPER_POSE_FOLD)
                # The OAM read here is what the next tick draws; the screen
                # in hand was drawn from the previous tick's OAM. Judge the
                # screen by the OAM it actually shows, or a panel can be
                # saved one frame before its body appears (Void Lord did).
                (shown_tiles, shown_pixels, shown_stands, shown_core), \
                    measured = measured, (
                    current_tiles, current_pixels, standing,
                    (pyboy.memory[giants[0] + 3]
                     | pyboy.memory[giants[0] + 4] << 8,
                     pyboy.memory[giants[0] + 7]
                     | pyboy.memory[giants[0] + 8] << 8),
                )
                # The most drawn body wins (#1649); tiles break a tie.
                if (shown_stands and standing and
                        (shown_pixels, shown_tiles) > (body_pixels, body_tiles)):
                    body_tiles = shown_tiles
                    body_pixels = shown_pixels
                    selected_frame = frame
                    selected_core = shown_core
                    image = pyboy.screen.image.convert("RGB").copy()
                if frame != 120:
                    # Metamorphosis is deliberately a long 64-gameplay-beat
                    # silhouette sequence. Sample twice as much cartridge time
                    # for Ember and compress it into the same 16-panel loop.
                    pyboy.tick(2 if stage == 2 else 1)
            if stage == 1 and pyboy.memory[giants[0] + 21] < 4:
                # The eight-row live upload deliberately spans safe VBlanks,
                # so a later compressed meal can land while the previous one
                # is still returning. Finish any missing meals one at a time,
                # synchronized to a complete gameplay loop, for the static
                # "final boss" panel. The 16-frame animation above remains a
                # truthful excerpt of the same growth process.
                while pyboy.memory[giants[0] + 21] < 4:
                    before_loop = (pyboy.memory[frame_counter]
                                   | pyboy.memory[frame_counter + 1] << 8)
                    for _ in range(240):
                        pyboy.tick()
                        now_loop = (pyboy.memory[frame_counter]
                                    | pyboy.memory[frame_counter + 1] << 8)
                        if now_loop != before_loop:
                            break
                    meal = pyboy.memory[giants[0] + 21]
                    food = ((60, 88), (76, 76), (92, 68), (100, 60))[meal]
                    pyboy.memory[giants[0] + 3] = food[0] - 12
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = food[1] - 12
                    pyboy.memory[giants[0] + 8] = 0
                    # A compressed animation beat may have landed while the
                    # previous banked BG upload was still returning. Restore
                    # the exact pre-meal state used by the live-ROM contract.
                    pyboy.memory[giants[0] + 15] = 0
                    pyboy.memory[giants[0] + 16] = 1
                    pyboy.memory[giants[0] + 21] = meal
                    pyboy.memory[giants[0] + 11] = 3
                    target = meal + 1
                    for _ in range(240):
                        pyboy.tick()
                        if pyboy.memory[giants[0] + 21] == target:
                            break
                    assert pyboy.memory[giants[0] + 21] == target, \
                        (f"gallery could not resolve Serpent meal {target}: "
                         f"state={pyboy.memory[giants[0] + 15]} "
                         f"timer={pyboy.memory[giants[0] + 16]} "
                         f"growth={pyboy.memory[giants[0] + 21]} "
                         f"flags={pyboy.memory[giants[0] + 1]:02x}")
                for _ in range(240):
                    pyboy.memory[player + 15] = 255
                    pyboy.tick()
                    if pyboy.memory[serpent_tail_visible] == 20:
                        break
                if pyboy.memory[serpent_tail_visible] < 20:
                    # The Serpent's growth pacing has changed since this
                    # staging was written; pose whatever body it grew (#659).
                    print(f"[boss-gallery] note: Serpent grew "
                          f"{pyboy.memory[serpent_tail_visible]} of 20 scales")
                # Fill the full history with an inner loop plus a substantial
                # second coil. Verdant owns twenty repeated OBJ scales and
                # every synthetic step preserves their eight-pixel connection.
                pyboy.memory[giants[0] + 15] = 1
                pyboy.memory[giants[0] + 10] = 220
                for y in range(40, 57, 8):
                    pyboy.memory[giants[0] + 3] = 120
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = y
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                for x in range(112, 79, -8):
                    pyboy.memory[giants[0] + 3] = x
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = 56
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                for y in range(48, 31, -8):
                    pyboy.memory[giants[0] + 3] = 80
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = y
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                for x in range(88, 105, 8):
                    pyboy.memory[giants[0] + 3] = x
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = 32
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                for y in range(40, 49, 8):
                    pyboy.memory[giants[0] + 3] = 104
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = y
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                for x in range(96, 87, -8):
                    pyboy.memory[giants[0] + 3] = x
                    pyboy.memory[giants[0] + 4] = 0
                    pyboy.memory[giants[0] + 7] = 48
                    pyboy.memory[giants[0] + 8] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick(4)
                # Capture the authored hood without an FX ring covering the
                # face. Damage now palette-flashes the hood without hiding it;
                # the animated gallery retains that live pulse.
                for slot in range(32):
                    ep = entities + slot * 28
                    if pyboy.memory[ep] == 4:
                        pyboy.memory[ep] = pyboy.memory[ep + 1] = 0
                pyboy.memory[giants[0] + 10] = 223
                # Let a complete banked draw beat land before taking the still.
                for _ in range(8):
                    pyboy.memory[giants[0] + 24] = 0
                    pyboy.memory[player + 15] = 255
                    pyboy.tick()
                body_tiles = max(body_tiles, pyboy.memory[serpent_tail_visible])
                # The staged coil is the still: judge its own pixels, not the
                # best of the unstaged window (#1649 review).
                body_pixels = body_pixels_in_frame(
                    pyboy.memory, tilemap, reach_queue, run_state)
                selected_frame = 121
                selected_core = (
                    pyboy.memory[giants[0] + 3]
                    | pyboy.memory[giants[0] + 4] << 8,
                    pyboy.memory[giants[0] + 7]
                    | pyboy.memory[giants[0] + 8] << 8,
                )
                image = pyboy.screen.image.convert("RGB").copy()
            if stage == 2:
                # The module count sees the Kiln King's BG body (#1637): it
                # meets the same 16-tile floor as every other Colossus.
                assert body_tiles >= 16, \
                    ("stage 3 never raised its Kiln King from the Kilnback "
                     f"pack: phase={pyboy.memory[cinder_phase]} "
                     f"timer={pyboy.memory[cinder_timer]} "
                     f"hp={pyboy.memory[giants[0] + 14]}")
            else:
                assert body_tiles >= 16, \
                    (f"stage {stage + 1} drew no Colossus body in frame "
                     f"(BG 55..63 cells, huge-body stamp, bar-v2 body, boss OBJ): "
                     f"{body_tiles}")
            assert body_pixels >= BODY_PIXEL_FLOOR, \
                (f"stage {stage + 1} panel shows a sliver: {body_pixels} body "
                 f"pixels ({body_tiles} tiles), floor {BODY_PIXEL_FLOOR}")
            assert len(stage_animation) == ANIMATION_FRAMES
            assert image.size == (160, 144)
            panels.append(image)
            animated_panels.append(stage_animation)
            counts.append(body_tiles)
            pixel_counts.append(body_pixels)
            print(f"[boss-gallery] {stage + 1} {name}: {body_tiles} body tiles, "
                  f"{body_pixels} body pixels at frame {selected_frame}, "
                  f"core={selected_core}")
        finally:
            pyboy.stop(save=False)

    hashes = [digest(panel) for panel in panels]
    assert len(set(hashes)) == 9, "boss gallery contains duplicate live frames"

    canvas = gallery_canvas(panels)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    temp = args.out.with_suffix(args.out.suffix + ".tmp")
    canvas.save(temp, format="PNG", optimize=True)
    temp.replace(args.out)

    animation = [gallery_canvas([
        animated_panels[stage][frame] for stage in range(len(NAMES))
    ]).convert("P", palette=Image.Palette.ADAPTIVE, colors=128)
        for frame in range(ANIMATION_FRAMES)]
    args.animated_out.parent.mkdir(parents=True, exist_ok=True)
    animated_temp = args.animated_out.with_suffix(
        args.animated_out.suffix + ".tmp")
    animation[0].save(
        animated_temp, format="GIF", save_all=True,
        append_images=animation[1:], duration=ANIMATION_FRAME_MS,
        loop=0, optimize=True, disposal=2,
    )
    animated_temp.replace(args.animated_out)
    print(f"[boss-gallery] wrote {args.out} and {args.animated_out} "
          f"frames={ANIMATION_FRAMES} bodies={counts} pixels={pixel_counts}")


if __name__ == "__main__":
    main()
