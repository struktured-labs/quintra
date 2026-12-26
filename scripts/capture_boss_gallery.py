#!/usr/bin/env python3
"""Render static and animated galleries from live Normal stage bosses."""
from __future__ import annotations

import argparse
import hashlib
import re
from collections import Counter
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
# teleport wisp: the gallery kept a wisp, a 20-tile sliver. Pixels can: they
# say when the whole body is drawn, and each panel must clear
# BODY_PIXEL_FLOOR. The reaper's wisp draws at most 152 body pixels, its fold
# 435, its standing poses up to 766; the stills draw 559 (The Unnamer) to
# about 3000 (the Sun Golem).
TILE_BYTES = 16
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


# --- Which frame is the still (#1692) ---------------------------------------
# A fixed window at the door showed every boss before it had fired, and the
# frame with the most body pixels moved with the slightest change in timing.
# The still is chosen by what it shows instead: the whole boss in the look it
# wears most of the fight, its curtain out in the room, the hero drawn, no
# notice in the HUD, no veil. All of that must hold for HOLD frames each side,
# and the moment whose *worst* frame shows the most bullets wins, so a fight
# that runs a few frames early or late gives the same kind of picture.
SETTLE = 240                    # the door's dimming, the entry notice
WATCH = 2100                    # 35 seconds: several of every boss's cycles
HOLD = 4
CLEAR = 6                       # px a bullet must be clear of the body to count
FULL_BODY = 0.85                # of the most body pixels seen in the watch
ENOUGH = 20                     # frames that would do, or the choice is luck
GOOD_CURTAIN = 3                # bullets on the worst frame of any still
REST = 60                       # frames after a blow or a throw: flash, shake, HUD
SAFE = 0xFB                     # i-frames; room.c hides the hero while bit 2 is set
ENT_BYTES, ENT_SLOTS = 28, 32
ENT_PROJECTILE, EF_ACTIVE, EF_PLAYER_PROJ = 1, 0x01, 0x10


def curtain_out(mem, entities: int, body) -> list[tuple[int, int]]:
    """Centres of the hostile bullets in the room, clear of every part of the body."""
    table = mem[entities:entities + ENT_SLOTS * ENT_BYTES]
    out = []
    for b in range(0, len(table), ENT_BYTES):
        if (table[b] != ENT_PROJECTILE or not table[b + 1] & EF_ACTIVE
                or table[b + 1] & EF_PLAYER_PROJ):
            continue
        # The room is wider than the LCD: from the world to the screen.
        x = table[b + 3] + (table[b + 4] << 8) + 4 - mem[0xFF43]
        y = table[b + 7] + (table[b + 8] << 8) + 4 - mem[0xFF42]
        if not (8 <= x < 152 and 12 <= y < 128):
            continue            # leaving, or on the wall
        if any(x0 - CLEAR <= x < x1 + CLEAR and y0 - CLEAR <= y < y1 + CLEAR
               for x0, y0, x1, y1 in body):
            continue
        out.append((x, y))
    return out


def body_parts(mem, reach_queue: int, room_counter: int, boxes) -> list:
    """The body on the LCD, part by part: its BG box, and each OBJ tile. One
    box round all of them would reach to the Golem's far fist."""
    parts = []
    scratch = reach_queue + SCRATCH_GOLEM_OFFSET
    cells = list(boxes)
    if (mem[scratch + GH_STATUE] == GH_STATUE_UP
            and mem[scratch + GH_STATUE + 1] == room_counter):
        cells.append(tuple(mem[scratch + GH_BOX + i] for i in range(4)))
    for bx, by, bw, bh in cells:
        x, y = (bx * 8 - mem[0xFF43]) & 255, (by * 8 - mem[0xFF42]) & 255
        parts.append((x, y, x + bw * 8, y + bh * 8))
    for slot in range(40):
        y, x, tile = (mem[0xFE00 + slot * 4 + i] for i in range(3))
        if y and x and 40 <= tile < 88:
            parts.append((x - 8, y - 16, x, y - 8))
    return parts


def hedge_cells(mem) -> list[int]:
    """Briar Crown's living hedge: the shown map cells on palette 6."""
    base = 0x9C00 if mem[0xFF40] & 0x08 else 0x9800
    return [base + y * 32 + x for x, y in visible_map_cells(mem)
            if mem[1, base + y * 32 + x] & 7 == 6]


def body_look(mem, bg_shadow: int, slots) -> tuple:
    """What the body wears: its OBJ palettes and, for a body in BG tiles, the
    colours of the given BG slots. A tell or a shut crown changes it. The
    white of a hit does not (boss_flash.h: palette RAM only): `clean` has it."""
    objs = {mem[0xFE00 + s * 4 + 3] & 7 for s in range(40)
            if mem[0xFE00 + s * 4] and 40 <= mem[0xFE00 + s * 4 + 2] < 88}
    colours = tuple(mem[bg_shadow + slot * 8 + k] for slot in slots for k in range(8))
    return tuple(sorted(objs)), colours


def hero_spot(mem, player: int) -> tuple[int, int]:
    """The hero's top left corner on the LCD."""
    return ((mem[player + 9] | mem[player + 10] << 8) - mem[0xFF43],
            (mem[player + 11] | mem[player + 12] << 8) - mem[0xFF42])


def hero_drawn(mem, player: int) -> bool:
    """Any OBJ in the hero's palette (1) on the hero's own spot: the safety
    blink leaves it out of OAM every few frames."""
    hx, hy = hero_spot(mem, player)
    return any(mem[0xFE00 + s * 4 + 3] & 7 == 1
               and abs(mem[0xFE00 + s * 4 + 1] - 8 - hx) <= 8
               and abs(mem[0xFE00 + s * 4] - 16 - hy) <= 8
               for s in range(40) if mem[0xFE00 + s * 4])


def rested(facts: list[dict]) -> list[dict]:
    """No frame is clean until REST frames after a `jolt`: a blow that landed,
    or the hero moved. Nobody holds the pad in the watch, so only a boss moves
    the hero: a body or Briar's hedge throws it clear, safe or not (#1828)."""
    since = REST
    for f in facts:
        since = 0 if f["jolt"] else since + 1
        f["clean"] = f["clean"] and since >= REST
    return facts


def choose_still(frames: list[dict], hold: int = HOLD) -> tuple[int, int, int]:
    """(index, bullets on its window's worst frame) of the still, and how many
    frames would have done. `frames` is
    the watch in order: pixels, look, bullets, clean, hero."""
    full = FULL_BODY * max(f["pixels"] for f in frames)
    looks = Counter(f["look"] for f in frames if f["pixels"] >= full)
    look = looks.most_common(1)[0][0]
    worth = [f["bullets"] if f["pixels"] >= full and f["look"] == look
             and f["clean"] else -1 for f in frames]
    best, good = (-1, hold), 0
    for mid in range(hold, len(frames) - hold):
        worst = min(worth[mid - hold:mid + hold + 1])
        if frames[mid]["hero"]:
            good += worst >= GOOD_CURTAIN
            if worst > best[0]:
                best = (worst, mid)
    return best[1], best[0], good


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


def live_core(mem, entities: int, stage: int) -> int:
    giants = [entities + slot * ENT_BYTES for slot in range(ENT_SLOTS)
              if mem[entities + slot * ENT_BYTES] == 2
              and mem[entities + slot * ENT_BYTES + 1] & 1
              and mem[entities + slot * ENT_BYTES + 20] & 1]
    assert len(giants) == 1, \
        f"stage {stage + 1} gallery expected one live weak point"
    assert mem[giants[0] + 19] == stage, \
        f"stage {stage + 1} gallery loaded the wrong boss pattern"
    return giants[0]


def watch_boss(rom: Path, addrs: dict[str, int], stage: int,
               late: int = 0) -> tuple[list[dict], list[Image.Image]]:
    """One live fight: every frame's facts and picture, from the door on.
    The hero stands there, safe, and never shoots. `late` holds the
    hero that many frames at the last door, so that the whole fight falls
    differently: for the timing test."""
    tilemap, entities, player, screen = (addrs[k] for k in (
        "_room_tilemap", "_entities", "_player", "_loop_current_screen"))
    (reach_queue, run_state, phase, reaper, veil, notice, flash, shadow) = (
        symbol_address(rom, name) for name in (
            "_reach_queue", "_run_state", "_cinder_phase", "_reaper_loaded",
            "_palette_veil", "_hud_notice_ticks", "_boss_flash_t",
            "_palette_bg_shadow"))
    syms = {name: symbol_address(rom, name) for name in MODULE_SYMBOLS}
    pyboy, _, _ = boot_to_stage(rom, addrs, stage, "normal", 0)
    facts: list[dict] = []
    images: list[Image.Image] = []
    try:
        advance_to_sanctuary(pyboy, addrs, stage)
        if late:
            pyboy.tick(late)
        advance_to_boss(pyboy, addrs, stage)
        mem = pyboy.memory
        core = live_core(mem, entities, stage)
        mem[player + 2] = mem[player + 1]
        hearts = [(c, mem[0, c], mem[1, c]) for c in range(0x9C00, 0x9C08)]
        shown = None
        stood = bytes(mem[player + 9:player + 13])
        for frame in range(SETTLE + WATCH):
            assert mem[screen] == 5, \
                f"stage {stage + 1} left its live boss room during capture"
            mem[player + 15] = SAFE
            healed = mem[player + 2] != mem[player + 1]
            if healed:
                # A Doom Strike goes past i-frames. Heal the hero, and put
                # back the hearts the HUD drew for this same health.
                mem[player + 2] = mem[player + 1]
                for cell, tile, attr in hearts:
                    mem[0, cell], mem[1, cell] = tile, attr
            if stage == 2 and frame == FUSE_AT:
                # The pack fuses into the Kiln King at three quarters of its
                # health (enemy_cinder.c): the fight's own next act.
                full = mem[core + 23]
                mem[core + 14] = full - (full >> 2)
            pyboy.tick()
            # The heart is gone on the glass until the frame after the heal.
            struck = healed or mem[player + 2] != mem[player + 1]
            stands_at = bytes(mem[player + 9:player + 13])
            jolt, stood = struck or stands_at != stood, stands_at
            boxes = module_boxes(mem, syms, stage)
            pixels = body_pixels_in_frame(mem, tilemap, reach_queue, run_state, boxes)
            tiles = body_tiles_in_frame(mem, tilemap, reach_queue, run_state, boxes)
            if stage == 1:
                # Briar Crown's head is OBJ; her hedge is BG cells anywhere in
                # the room. It is body to look at, not a place bullets hide.
                hedge = hedge_cells(mem)
                tiles += len(hedge)
                pixels += sum(bg_cell_pixels(mem, cell) for cell in hedge)
            stands = (mem[phase] == 2 if stage == 2
                      else mem[reaper] < REAPER_POSE_FOLD if stage == 5 else True)
            now = dict(
                pixels=pixels if stands else 0,
                tiles=tiles,
                look=body_look(mem, shadow, LOOK_SLOTS.get(stage, ())),
                bullets=len(curtain_out(mem, entities, body_parts(
                    mem, reach_queue, mem[run_state + 1], boxes))),
                clean=not (mem[veil] or mem[notice] or mem[flash]),
                jolt=jolt,
                hero=hero_drawn(mem, player),
                at=hero_spot(mem, player))
            # The OAM read here is what the next tick draws; the screen in
            # hand was drawn from the previous tick's. Pair them (#687).
            if shown is not None:
                facts.append(shown)
                images.append(pyboy.screen.image.convert("RGB").copy())
            shown = now
    finally:
        pyboy.stop(save=False)
    return rested(facts), images


MODULE_SYMBOLS = ("_kiln_on", "_kiln_dead", "_kiln_tx", "_kiln_ty", "_wy_dead",
                  "_wy_sunk", "_wy_tx", "_wy_ty", "_bog_dead")
# BG palette slots a body in BG tiles is painted with. The Sun Golem's slot 6
# is his heart's idle glow: it changes every 8 ticks and is no tell.
LOOK_SLOTS = {0: (5, 6), 2: (5, 6), 3: (5, 6), 4: (5, 6), 6: (5,), 7: (5, 6)}
FUSE_AT = 40


def pick(facts: list[dict], stage: int) -> int:
    """The still's index in the watch, checked."""
    at, bullets, good = choose_still(facts[SETTLE:])
    at += SETTLE
    f = facts[at]
    name = NAMES[stage]
    assert f["tiles"] >= 16, f"{name} drew no Colossus body: {f['tiles']} tiles"
    assert f["pixels"] >= BODY_PIXEL_FLOOR, \
        f"{name} panel shows a sliver: {f['pixels']} body pixels, floor {BODY_PIXEL_FLOOR}"
    assert bullets >= GOOD_CURTAIN, \
        f"{name} never held a curtain of {GOOD_CURTAIN} clear of its body ({bullets})"
    assert good >= ENOUGH, \
        f"{name}: only {good} frames would do, so the next change in timing may leave none"
    print(f"[boss-gallery] {stage + 1} {name}: {f['tiles']} body tiles, "
          f"{f['pixels']} body pixels, {bullets} bullets or more within "
          f"{HOLD} frames of frame {at}; {good} frames would do")
    return at


def loop_frames(at: int, stage: int, length: int) -> range:
    """The panel's loop. The still sits in the middle of it; the Kiln King's
    runs at half the rate, from the pack through the fusion to his first fire."""
    stride = ANIMATION_STRIDE * (2 if stage == 2 else 1)
    span = ANIMATION_FRAMES * stride
    first = FUSE_AT if stage == 2 else max(0, min(at - span // 2, length - span))
    return range(first, first + span, stride)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--animated-out", type=Path,
                        default=DEFAULT_ANIMATED_OUT)
    parser.add_argument("--late", type=int, default=0,
                        help="wait this many frames before each arena")
    args = parser.parse_args()
    args.rom = args.rom.resolve()
    select_rom_topology(args.rom)
    addrs = symbol_addresses(args.rom)

    panels: list[Image.Image] = []
    animated_panels: list[list[Image.Image]] = []
    for stage in range(len(NAMES)):
        facts, images = watch_boss(args.rom, addrs, stage, args.late)
        at = pick(facts, stage)
        loop = [images[f] for f in loop_frames(at, stage, len(images))]
        assert len(loop) == ANIMATION_FRAMES
        panels.append(images[at])
        animated_panels.append(loop)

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
          f"frames={ANIMATION_FRAMES}")


if __name__ == "__main__":
    main()
