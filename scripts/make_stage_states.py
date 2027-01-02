#!/usr/bin/env python3
"""Create deterministic, progression-aware PyBoy checkpoints for Quintra.

The fixtures are external developer saves, never cartridge saves.  Each one
boots a blank-SRAM cartridge, uses the real title/class/dungeon-entry flow,
adds a deterministic version of the guaranteed prior-boss reward curve, and
publishes stage-entry, scrolling dungeon-court, pre-boss sanctuary, live-boss,
post-boss Riftwild, and village checkpoints in a manifest binding ROM,
emulator version, filename, and state hash.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
from importlib.metadata import version
from pathlib import Path

from pyboy import PyBoy
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, VILLAGE_ROOM, dungeon_entry_room,
    dungeon_predecessor, dungeon_size,
)
from quintra_vignettes import mute_vignettes
from quintra_vram import vram


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROM = ROOT / "rom/working/quintra.gbc"
ROOM_W, ROOM_H = 20, 17
BGT_PORTAL = 34
BGT_DOOR = 3
BGT_BOSS_GATE_L = 72
BGT_BOSS_GATE_R = 73
ZELDA_CELL_DUNGEON_ENTRANCE = 6
SCREEN_ROOM = 5
SCREEN_DIALOG = 10
DIR_NONE = 0xFF
HP_CAP = 16          # half-hearts, src/render/hud.h
IRON_HEART = 20      # ITEM_ID_IRON_HEART, src/game/pickup.h
BLANK_SRAM_BYTES = 32 * 1024
CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
DUNGEON_GRID_W = 6
REGIONAL_RIFTWILD = False


def select_rom_topology(rom: Path) -> None:
    """Keep the mandatory pre-build checkpoint pass valid across the ABI seam.

    The preamble intentionally exercises the currently linked ROM before a new
    one is produced. Presence of the new topology helper in that ROM's linker
    symbols is stronger evidence than source version text.
    """
    global STAGE_START, STAGE_BOSS_ROOM, VILLAGE_ROOM, DUNGEON_GRID_W
    global REGIONAL_RIFTWILD
    symbols = rom.with_suffix(".noi").read_text()
    REGIONAL_RIFTWILD = "DEF _run_state_riftwild_gate_screen " in symbols
    image = rom.read_bytes()
    if "DEF _run_state_boss_room " not in symbols:
        DUNGEON_GRID_W = 1
        STAGE_START = (0, 7, 13, 20, 25, 31, 38, 43, 49)
        STAGE_BOSS_ROOM = (6, 12, 18, 24, 30, 36, 42, 48, 54)
        VILLAGE_ROOM = {3: 19, 6: 37}
    elif b"v0.18.55" in image:
        DUNGEON_GRID_W = 4
        # v0.18.55 introduced explicit topology and the wide Compass, then
        # the next milestone enlarged that topology again after playtesting.
        # The mandatory pre-link checkpoint pass must still understand the
        # one known intermediate ROM. Newer versions retain the expanded
        # 10..16-room layout and must not fall back merely because their title
        # string changed.
        STAGE_START = (0, 7, 15, 25, 34, 44, 55, 66, 77)
        STAGE_BOSS_ROOM = (6, 14, 23, 33, 43, 53, 65, 76, 88)
        VILLAGE_ROOM = {3: 24, 6: 54}
    elif b"v0.18.58" in image or b"v0.18.59" in image:
        DUNGEON_GRID_W = 4
        # Last released/development 4x4 ROMs. The mandatory pre-link state
        # pass runs against them before v0.18.60's 5x4 source can be linked.
        STAGE_START = (0, 10, 21, 34, 46, 59, 74, 88, 103)
        STAGE_BOSS_ROOM = (9, 20, 32, 45, 58, 72, 87, 102, 118)
        VILLAGE_ROOM = {3: 33, 6: 73}
    elif b"v0.18.60" in image or b"v0.18.61" in image:
        DUNGEON_GRID_W = 5
        # The mandatory pre-link pass sees the last released 5x4 ROM before
        # the 6x5 source has produced its first cartridge.
        STAGE_START = (0, 14, 29, 46, 62, 79, 98, 116, 135)
        STAGE_BOSS_ROOM = (13, 28, 44, 61, 78, 96, 115, 134, 154)
        VILLAGE_ROOM = {3: 45, 6: 97}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


VEIL_ADDR: int | None = None


def room_visible(pyboy: PyBoy) -> bool:
    """LCD on and the #1029 veil down: the room is actually on screen."""
    if not pyboy.memory[0xFF40] & 0x80:
        return False
    return VEIL_ADDR is None or pyboy.memory[VEIL_ADDR] == 0


def symbol_addresses(rom: Path) -> dict[str, int]:
    noi = rom.with_suffix(".noi")
    text = noi.read_text()
    result: dict[str, int] = {}
    for name in ("_run_state", "_player", "_entities", "_room_tilemap",
                 "_loop_frame_counter",
                 "_loop_current_screen", "_room_puzzle_kind",
                 "_room_puzzle_locked", "_room_world_width",
                 "_room_world_height", "_room_camera_x", "_room_camera_y",
                 "_procgen_current_room_is_large",
                 "_sl_n", "_sl_x", "_sl_y", "_sl_kind", "_sl_ang",
                 "_sl_solved_ang", "_sl_lit", "_sl_crystal_x",
                 "_sl_crystal_y"):
        match = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", text)
        if not match:
            raise RuntimeError(f"missing ROM symbol {name} in {noi}")
        result[name] = int(match.group(1), 16)
    # The LCD-on room rebuild (#1029, lcd_veil.c) turns the LCD back on
    # behind black palettes before the room is shown; settle_room also
    # waits for that veil to come down.
    match = re.search(r"DEF _palette_veil 0x([0-9A-Fa-f]+)", text)
    global VEIL_ADDR
    VEIL_ADDR = int(match.group(1), 16) if match else None
    return result


def new_emulator(rom: Path) -> tuple[PyBoy, io.BytesIO]:
    """Boot with explicit blank in-memory SRAM, independent of local saves."""
    ram = io.BytesIO(bytes(BLANK_SRAM_BYTES))
    return PyBoy(str(rom), window="null", cgb=True, ram_file=ram), ram


def put16(pyboy: PyBoy, address: int, value: int) -> None:
    pyboy.memory[address] = value & 0xFF
    pyboy.memory[address + 1] = (value >> 8) & 0xFF


def get32(pyboy: PyBoy, address: int) -> int:
    return sum(pyboy.memory[address + i] << (i * 8) for i in range(4))


def stage_entry_room(stage: int, seed: int = 0x51A6D00D) -> int:
    """Return the first actual combat room for zero-based stage ``stage``."""
    # A genuine Riftwild or title-warp entry lands on the seeded start cell.
    return dungeon_entry_room(stage, seed)


def riftwild_return_screen(bosses_beaten: int) -> int:
    if not REGIONAL_RIFTWILD or bosses_beaten <= 0:
        return 0
    return (0, 8, 21)[(bosses_beaten - 1) % 3]


def riftwild_gate_screen(bosses_beaten: int) -> int:
    if not REGIONAL_RIFTWILD:
        return 8
    step = 0 if bosses_beaten <= 0 else (bosses_beaten - 1) % 3
    return (8, 21, 34)[step]


def dungeon_cell_xy(cell: int) -> tuple[int, int]:
    row, offset = divmod(cell, DUNGEON_GRID_W)
    return (((DUNGEON_GRID_W - 1 - offset) if row & 1 else offset), row)


def graph_direction(source: int, target: int) -> str:
    sx, sy = dungeon_cell_xy(source)
    tx, ty = dungeon_cell_xy(target)
    delta = tx - sx, ty - sy
    return {
        (0, -1): "up", (1, 0): "right",
        (0, 1): "down", (-1, 0): "left",
    }[delta]


def cross_graph_edge(pyboy: PyBoy, player: int, tilemap: int, direction: str) -> None:
    """Place the synthetic fixture at one real reciprocal graph threshold."""
    if direction == "up":
        put16(pyboy, player + 9, 72); put16(pyboy, player + 11, 0)
        pyboy.memory[tilemap + 9] = pyboy.memory[tilemap + 10] = BGT_DOOR
    elif direction == "right":
        put16(pyboy, player + 9, 144); put16(pyboy, player + 11, 60)
        pyboy.memory[tilemap + 8 * 20 + 19] = BGT_DOOR
        pyboy.memory[tilemap + 9 * 20 + 19] = BGT_DOOR
    elif direction == "down":
        put16(pyboy, player + 9, 72); put16(pyboy, player + 11, 120)
        pyboy.memory[tilemap + 16 * 20 + 9] = BGT_DOOR
        pyboy.memory[tilemap + 16 * 20 + 10] = BGT_DOOR
    else:
        put16(pyboy, player + 9, 0); put16(pyboy, player + 11, 60)
        pyboy.memory[tilemap + 8 * 20] = BGT_DOOR
        pyboy.memory[tilemap + 9 * 20] = BGT_DOOR
    pyboy.button_press(direction)


def normalize_compact_source(pyboy: PyBoy, addrs: dict[str, int]) -> None:
    """Give a synthetic threshold fixture the compact geometry it authors.

    Stage entry checkpoints can now retain a legitimate scrolling camera.
    Helpers that rewrite only the logical room counter must not accidentally
    carry those bounds into an unrelated pre-court, pre-sanctuary, or defeated
    boss source. The destination remains cartridge-generated through input.
    """
    pyboy.memory[addrs["_procgen_current_room_is_large"]] = 0
    pyboy.memory[addrs["_room_world_width"]] = ROOM_W * 8
    pyboy.memory[addrs["_room_world_height"]] = ROOM_H * 8
    pyboy.memory[addrs["_room_camera_x"]] = 0
    pyboy.memory[addrs["_room_camera_y"]] = 0
    pyboy.memory[0xFF43] = pyboy.memory[0xFF42] = 0


# player.maxwill_level; maxwill_xp (u16) follows it.
MAXWILL_OFFSET = 49
# Typical cumulative kill XP entering stage N+1 (spec 2026-11-21, §2 table:
# ~120 / ~265 / ~410 / ~575 / ~750 after stages 1-5).
MAXWILL_PRIOR_XP = (0, 120, 265, 410, 575, 750)


# --build typical (#1268): per class, the stats a thorough run has on
# entering each stage, from scripts/balance_stat_curve.py. None keeps the
# guaranteed-only build every test fixture is made with.
TYPICAL_BUILD: dict | None = None


def load_typical_build(model_root: Path | None, header: Path | None, quantile: float = 0.5) -> dict:
    import balance_stat_curve as curve
    res = curve.model(400, root=model_root, header=header, quantile=quantile)
    return {CHAMPIONS.index(name): r["after_stage"] for name, r in res.items()}


def apply_typical_build(pyboy: PyBoy, player: int, stage: int) -> None:
    """Overwrite ATK/DEF/SPD/LCK and max MP with the model's median after
    `stage` cleared stages. Max HP stays apply_prior_progression's (#1276)."""
    if TYPICAL_BUILD is None or stage == 0:
        return
    row = TYPICAL_BUILD[pyboy.memory[player]][stage - 1]
    pyboy.memory[player + 5] = int(row["atk"])
    pyboy.memory[player + 6] = int(row["def"])
    pyboy.memory[player + 7] = int(row["spd"])
    pyboy.memory[player + 8] = int(row["lck"])
    pyboy.memory[player + 3] = pyboy.memory[player + 4] = int(row["mp"])


# #1997: a thorough player finds both of a region's heart containers (its
# Riftwild vault's and its first dungeon's hidden one, #1276), not one.
STRONG_HEARTS = False


def apply_prior_progression(pyboy: PyBoy, rs: int, player: int, stage: int,
                            arrival: bool = False) -> None:
    """Model the guaranteed build curve earned before this stage.

    A real boss gives one of three class-attuned combat relics.  The fixed
    PowerStone/Swift Fang/VampSigil cycle is intentionally representative,
    deterministic, and never stronger than collecting the same live drops.
    Max HP comes from secrets (#1276): one heart container (an Iron Heart,
    +2 max HP, capped at HP_CAP) found a region, the first by the third
    stage, i.e. after 2, 5 and 8 cleared stages, as run_init.c's stage warp
    models it.  Passive relics coalesce in the Pack, one slot per id, in
    pickup order (relic, then heart), as apply_item_effects() stores them.

    ``arrival`` (#1494) is the hero walking out of the last cleared stage's
    arena into the Riftwild. That Colossus's relic is in hand (a player picks
    it up), but a heart due at this stage count is the region's vault heart,
    which waits in this very Riftwild: the hero has not found it yet. Granting
    it on arrival put the stage-2 Riftwild state at 10/10 where a real
    post-Briar hero holds 8, and its sweep column read 0 deaths of 15 while
    15 of 30 post-Briar runs died there.
    """
    rewards = (22, 27, 29)
    # Max-Will mastery (spec 2026-11-21 §2): a typical run's cumulative
    # kill XP after each cleared stage, spent L1->L2->L3->L4 at 80/160/280.
    xp = MAXWILL_PRIOR_XP[min(stage, len(MAXWILL_PRIOR_XP) - 1)]
    maxwill = 1
    for need in (80, 160, 280):
        if xp < need:
            break
        xp -= need
        maxwill += 1
    if maxwill >= 4:
        xp = 0
    pyboy.memory[player + MAXWILL_OFFSET] = maxwill
    put16(pyboy, player + MAXWILL_OFFSET + 1, xp)
    hp_max = pyboy.memory[player + 1]
    atk = pyboy.memory[player + 5]
    spd = pyboy.memory[player + 7]
    pack = []
    for i in range(stage):
        item = rewards[i % len(rewards)]
        heart = i in ((1, 2, 4, 5, 7, 8) if STRONG_HEARTS else (1, 4, 7)) and not (arrival and i == stage - 1)
        for held in (item, IRON_HEART) if heart else (item,):
            if held not in pack:
                pack.append(held)
        if item == 22:  # PowerStone: +1 ATK
            atk = min(15, atk + 1)
        elif item == 27:  # Swift Fang: +1 ATK, +1 SPD
            atk = min(15, atk + 1)
            spd = min(9, spd + 1)
        else:  # VampSigil: +1 ATK (no max HP since #1276)
            atk = min(15, atk + 1)
        if heart:
            hp_max = min(HP_CAP, hp_max + 2)  # a secret's Iron Heart
    for k, held in enumerate(pack):
        pyboy.memory[player + 24 + k] = held
    pyboy.memory[player + 1] = hp_max
    pyboy.memory[player + 2] = hp_max
    pyboy.memory[player + 5] = atk
    pyboy.memory[player + 7] = spd
    put16(pyboy, player + 16, min(999, stage * 8))
    pyboy.memory[rs + 9] = min(255, stage * 4)   # rooms cleared
    put16(pyboy, rs + 14, min(65535, stage * 750))
    pyboy.memory[rs + 16] = min(255, stage * 12)  # enemies killed


def settle_room(pyboy: PyBoy, tilemap: int, *, normalize_scroll: bool = True,
                reject_tiles: bytes | None = None) -> None:
    """Wait until CGB uploads and the stage-entry fade have committed."""
    previous = None
    stable = 0
    for _ in range(240):
        pyboy.tick()
        tiles = bytes(pyboy.memory[tilemap + i] for i in range(ROOM_W * ROOM_H))
        lcd_on = room_visible(pyboy)
        # A streamed Zelda-style transition installs the destination's logical
        # tilemap before its blocking scroll routine has returned. Tile bytes
        # can therefore be stable while the LCD still shows two half-rooms.
        # Publish only after both hardware scroll registers are normalized.
        scroll_ready = (not normalize_scroll
                        or (pyboy.memory[0xFF43] == 0
                            and pyboy.memory[0xFF42] == 0))
        committed = (not any(tile & 0x80 for tile in tiles)
                     and scroll_ready and tiles != reject_tiles)
        stable = stable + 1 if lcd_on and committed and tiles == previous else 0
        previous = tiles
        if stable >= 10:
            return
    raise RuntimeError("stage room did not settle within 240 frames")


def _puzzle_feet_on(pyboy: PyBoy, player: int, tx: int, ty: int) -> None:
    put16(pyboy, player + 9, tx * 8 - 8)
    put16(pyboy, player + 11, ty * 8 - 12)
    for _ in range(3):
        pyboy.tick()


def solve_entry_puzzle(pyboy: PyBoy, addrs: dict[str, int]) -> None:
    """Resolve a locked entry fixture through its live interaction contract.

    Checkpoint/gallery setup may position the champion, but it never clears
    the lock bit or solved bit directly: the cartridge must observe the cairn
    move or the correct ordered rune contacts and release its own doors.
    """
    player = addrs["_player"]
    tilemap = addrs["_room_tilemap"]
    kind = pyboy.memory[addrs["_room_puzzle_kind"]]
    locked = addrs["_room_puzzle_locked"]
    if not pyboy.memory[locked]:
        return
    if kind == 1:  # PUZZLE_PUSH_SEAL
        blocks = [(x, y) for y in range(1, ROOM_H - 1)
                  for x in range(1, ROOM_W - 1)
                  if pyboy.memory[tilemap + y * ROOM_W + x] == 25]
        if len(blocks) != 1:
            raise RuntimeError(f"push puzzle expected one cairn, got {blocks}")
        # Shove along the room's route (#2065, quintra_push_seal.py).
        import quintra_push_seal as qps
        rs = addrs["_run_state"]
        _start, legs, _tiles = qps.live(pyboy, rs, 2 if pyboy.memory[rs + 11] else 1)
        for way in legs:
            bx, by = [(x, y) for y in range(1, ROOM_H - 1) for x in range(1, ROOM_W - 1)
                      if pyboy.memory[tilemap + y * ROOM_W + x] == 25][0]
            put16(pyboy, player + 9, {"right": bx * 8 - 20, "left": (bx + 2) * 8 + 4}.get(way, bx * 8))
            put16(pyboy, player + 11, {"down": by * 8 - 20, "up": (by + 2) * 8 + 4}.get(way, by * 8 - 8))
            pyboy.button_press(way)
            try:
                for _ in range(120):
                    pyboy.tick()
                    if pyboy.memory[tilemap + by * ROOM_W + bx] != 25 or not pyboy.memory[locked]:
                        break
            finally:
                pyboy.button_release(way)
            for _ in range(30):
                pyboy.tick()
        if not pyboy.memory[locked]:
            return
    elif kind == 2:  # PUZZLE_RUNE_SEQUENCE
        runes = [(x, y) for y in range(1, ROOM_H - 1)
                 for x in range(1, ROOM_W - 1)
                 if pyboy.memory[tilemap + y * ROOM_W + x] == 33]
        expected = 3 if pyboy.memory[addrs["_run_state"] + 11] == 0 \
            else 4 if pyboy.memory[addrs["_run_state"] + 11] == 1 else 5
        if len(runes) != expected:
            raise RuntimeError(
                f"rune puzzle expected {expected} runes, got {runes}")

        def off() -> None:
            _puzzle_feet_on(pyboy, player, 10, 13)

        prefix = []

        def lit(rune: tuple[int, int]) -> bool:
            return pyboy.memory[tilemap + rune[1] * ROOM_W + rune[0]] == 19

        while pyboy.memory[locked] and len(prefix) < len(runes):
            found = None
            for rune in runes:
                if rune in prefix:
                    continue
                if prefix and not all(lit(known) for known in prefix):
                    for known in prefix:
                        _puzzle_feet_on(pyboy, player, *known)
                        off()
                _puzzle_feet_on(pyboy, player, *rune)
                if (not pyboy.memory[locked]
                        or all(lit(known) for known in (*prefix, rune))):
                    prefix.append(rune)
                    found = rune
                    off()
                    break
                off()
            if found is None:
                raise RuntimeError(
                    f"rune puzzle exposed no valid tone after {prefix}")
        if not pyboy.memory[locked]:
            return
    elif kind == 5:  # PUZZLE_SUN_LATTICE
        _solve_sun_lattice(pyboy, addrs, player, tilemap, locked)
        if not pyboy.memory[locked]:
            return
    raise RuntimeError(f"could not solve entry puzzle kind {kind}")


def _solve_sun_lattice(pyboy, addrs, player, tilemap, locked) -> None:
    """Shatter any blocker, then strike the vanes a BFS says to turn."""
    import sun_lattice_harness as slh
    sym = {name: addrs[name] for name in (
        "_sl_n", "_sl_x", "_sl_y", "_sl_kind", "_sl_ang", "_sl_solved_ang",
        "_sl_lit", "_sl_crystal_x", "_sl_crystal_y")}
    cx = pyboy.memory[sym["_sl_crystal_x"]]
    cy = pyboy.memory[sym["_sl_crystal_y"]]
    if cx != 0xFF and pyboy.memory[tilemap + cy * ROOM_W + cx] == 22:
        slh.strike(pyboy, player, tilemap, cx, cy,
                   lambda: pyboy.memory[tilemap + cy * ROOM_W + cx] != 22)
    # Replan after each strike: spread shots can graze a neighbouring vane.
    for _ in range(48):   # up to three strikes per vane (#324)
        if not pyboy.memory[locked]:
            return
        fixtures = slh.read_state(pyboy, sym)
        tiles = [pyboy.memory[tilemap + i] for i in range(ROOM_W * ROOM_H)]
        plan = slh.solve(fixtures, tiles)
        if plan is None:
            return
        if plan:
            i = plan[0]
            before = pyboy.memory[sym["_sl_ang"] + i]
            slh.strike(pyboy, player, tilemap, fixtures[i]["x"], fixtures[i]["y"],
                       lambda: pyboy.memory[sym["_sl_ang"] + i] != before)
        pyboy.tick(30 if not plan else 10)


def advance_to_court(pyboy: PyBoy, addrs: dict[str, int], stage: int) -> int:
    """Cross a real graph edge into the stage's first scrolling turn court.

    The checkpoint stays procgen-first: external setup only positions the
    already-qualified run at local room four, then ordinary controller input
    asks the cartridge to generate local room five, its 248x248 architecture,
    far encounter, camera, reciprocal doors, and stage presentation.
    """
    rs, player = addrs["_run_state"], addrs["_player"]
    entities, tilemap = addrs["_entities"], addrs["_room_tilemap"]
    solve_entry_puzzle(pyboy, addrs)
    target = STAGE_START[stage] + 5
    pyboy.memory[rs + 1] = target - 1
    pyboy.memory[rs + 6] = DIR_NONE
    normalize_compact_source(pyboy, addrs)
    # A hands-on court checkpoint should show the route that led there on the
    # Compass rather than an isolated current square.
    pyboy.memory[rs + 20] = 0x3F
    for i in range(32):
        entity = entities + i * 28
        if pyboy.memory[entity] == 2:
            pyboy.memory[entity] = pyboy.memory[entity + 1] = 0
    direction = graph_direction(4, 5)
    cross_graph_edge(pyboy, player, tilemap, direction)
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 1] == target:
                break
    finally:
        pyboy.button_release(direction)
    if pyboy.memory[rs + 1] != target:
        raise RuntimeError(f"could not enter dungeon court {stage + 1}")
    # The centered no-direction fallback is valid live gameplay and can
    # already own nonzero camera scroll in a two-axis room.
    settle_room(pyboy, tilemap, normalize_scroll=False)
    pyboy.memory[player + 2] = pyboy.memory[player + 1]
    return target


def advance_to_sanctuary(pyboy: PyBoy, addrs: dict[str, int], stage: int) -> int:
    """Enter the real full-heal room immediately before this stage's boss.

    The fixture crosses an ordinary north threshold from the prior room so
    the cartridge generates the sanctuary, marked forward gate, stage music,
    and return edge itself. The saved player arrives at the south side, before
    the proximity roar; walking north exercises the entire warning contract.
    """
    rs, player = addrs["_run_state"], addrs["_player"]
    entities, tilemap = addrs["_entities"], addrs["_room_tilemap"]
    solve_entry_puzzle(pyboy, addrs)
    target = STAGE_BOSS_ROOM[stage] - 1
    target_local = target - STAGE_START[stage]
    source_local, direction_id = dungeon_predecessor(
        target_local, dungeon_size(stage), get32(pyboy, rs + 2), stage)
    pyboy.memory[rs + 1] = STAGE_START[stage] + source_local
    pyboy.memory[rs + 6] = 0xFF  # DIR_NONE before the synthetic approach
    normalize_compact_source(pyboy, addrs)
    put16(pyboy, rs + 23,
          (pyboy.memory[rs + 23] | pyboy.memory[rs + 24] << 8) | (1 << stage))
    # This synthetic approach represents a completed generated mission, not
    # the historical fixed-room subset: Trial + Warden + Waystone + Deep Gate
    # live in dungeon_puzzles; Deep Warden + remote switch live in phase.
    pyboy.memory[rs + 27] |= 0xC9
    pyboy.memory[rs + 28] |= 0x84
    for i in range(32):
        entity = entities + i * 28
        if pyboy.memory[entity] == 2:
            pyboy.memory[entity] = pyboy.memory[entity + 1] = 0
    direction = ("up", "right", "down", "left")[direction_id]
    cross_graph_edge(pyboy, player, tilemap, direction)
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 1] == target:
                break
    finally:
        pyboy.button_release(direction)
    if pyboy.memory[rs + 1] != target:
        raise RuntimeError(f"could not enter sanctuary {stage + 1}")
    settle_room(pyboy, tilemap)
    wait_for_marked_gate(pyboy)
    return target


def advance_to_boss(pyboy: PyBoy, addrs: dict[str, int], stage: int) -> int:
    """Cross the sanctuary's real marked north gate into the live boss.

    This is developer-fixture setup, like the progression curve above: WRAM is
    arranged outside the shipped ROM only to position the hero at the already
    generated threshold. Ordinary controller/transition code generates the
    actual encounter with its authored music, palette, body, and build.
    """
    rs, player = addrs["_run_state"], addrs["_player"]
    tilemap = addrs["_room_tilemap"]
    target = STAGE_BOSS_ROOM[stage]
    if pyboy.memory[rs + 1] != target - 1:
        raise RuntimeError(f"boss {stage + 1} fixture did not begin in sanctuary")
    put16(pyboy, rs + 23,
          (pyboy.memory[rs + 23] | pyboy.memory[rs + 24] << 8) | (1 << stage))
    pyboy.memory[rs + 27] |= 0xC9
    pyboy.memory[rs + 28] |= 0x84
    source_local = target - 1 - STAGE_START[stage]
    target_local = target - STAGE_START[stage]
    direction = graph_direction(source_local, target_local)
    cross_graph_edge(pyboy, player, tilemap, direction)
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 1] == target:
                break
    finally:
        pyboy.button_release(direction)
    if pyboy.memory[rs + 1] != target:
        raise RuntimeError(f"could not enter boss {stage + 1}")
    # Boss bodies deliberately breathe through bounded camera motion; unlike
    # a streamed room transition, their nonzero scroll is finished gameplay.
    settle_room(pyboy, tilemap, normalize_scroll=False)
    pyboy.memory[player + 2] = pyboy.memory[player + 1]
    return target


def advance_to_village(pyboy: PyBoy, addrs: dict[str, int],
                       after_stage: int) -> int:
    """Build a real arrival-square checkpoint after dungeon 3 or 6.

    A normal defeated boss exits through Riftwild before reaching town, so a
    village fixture cannot merely rename a dungeon entry state. Arrange the
    pre-town counter, cross its ordinary east threshold, then visit the market
    and return. That final round-trip regenerates the arrival with the real
    post-region palette, music, residents, civic exits, and upcoming build.
    """
    if after_stage not in (3, 6):
        raise ValueError("villages exist only after stages 3 and 6")
    rs, player = addrs["_run_state"], addrs["_player"]
    entities, tilemap = addrs["_entities"], addrs["_room_tilemap"]
    target = VILLAGE_ROOM[after_stage]
    # Villages are reached from the post-boss Riftwild gate, not from a fake
    # linear dungeon counter. Recreate that real portal transaction: the gate
    # calls begin_dungeon(), increments the defeated boss room into the fixed
    # town counter, and loads all civic presentation through cartridge code.
    pyboy.memory[rs + 1] = STAGE_BOSS_ROOM[after_stage - 1]
    pyboy.memory[rs + 11] = after_stage
    pyboy.memory[rs + 17] = 1
    pyboy.memory[rs + 18] = riftwild_gate_screen(after_stage)
    pyboy.memory[rs + 47] |= 1 << (2 + ((after_stage - 1) % 3))
    pyboy.memory[rs + 19] = 0
    pyboy.memory[rs + 6] = 0xFF
    for i in range(32):
        entity = entities + i * 28
        if pyboy.memory[entity] == 2:
            pyboy.memory[entity] = pyboy.memory[entity + 1] = 0
    pyboy.memory[tilemap + 8 * ROOM_W + 10] = 34  # BGT_PORTAL
    put16(pyboy, player + 9, 72)
    put16(pyboy, player + 11, 52)
    for _ in range(120):
        pyboy.tick()
        if pyboy.memory[rs + 1] == target and not pyboy.memory[rs + 17]:
            break
    if pyboy.memory[rs + 1] != target or pyboy.memory[rs + 19] != 0:
        raise RuntimeError(f"could not enter village after stage {after_stage}")
    settle_room(pyboy, tilemap)

    # Arrival east -> market.
    put16(pyboy, player + 9, 144)
    put16(pyboy, player + 11, 60)
    pyboy.button_press("right")
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 19] == 1:
                break
    finally:
        pyboy.button_release("right")
    if pyboy.memory[rs + 19] != 1:
        raise RuntimeError(f"village {after_stage // 3} market edge is broken")
    settle_room(pyboy, tilemap)

    # Market west -> correctly themed arrival square.
    put16(pyboy, player + 9, 0)
    put16(pyboy, player + 11, 60)
    pyboy.button_press("left")
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 19] == 0:
                break
    finally:
        pyboy.button_release("left")
    if pyboy.memory[rs + 19] != 0:
        raise RuntimeError(f"village {after_stage // 3} return edge is broken")
    settle_room(pyboy, tilemap)
    pyboy.memory[player + 2] = pyboy.memory[player + 1]
    return target


def advance_to_riftwild(pyboy: PyBoy, addrs: dict[str, int],
                        after_stage: int) -> int:
    """Cross a defeated boss room's real south door into its regional return.

    ``boot_to_stage(after_stage)`` has already installed the build and boss
    count earned through that dungeon. Rewind only the visible room counter to
    the defeated boss, clear its dead encounter table, and take the same
    cardinal exit a player uses. The cartridge itself initializes fog of war,
    generates the outdoor roster/terrain, places the hero, and selects music.
    """
    if not 1 <= after_stage <= 8:
        raise ValueError("Riftwild checkpoints exist only after stages 1 through 8")
    rs, player = addrs["_run_state"], addrs["_player"]
    entities, tilemap = addrs["_entities"], addrs["_room_tilemap"]
    solve_entry_puzzle(pyboy, addrs)
    target = STAGE_BOSS_ROOM[after_stage - 1]
    if pyboy.memory[rs + 11] != after_stage:
        raise RuntimeError(f"Riftwild progression drifted after stage {after_stage}")
    pyboy.memory[rs + 1] = target
    pyboy.memory[rs + 6] = DIR_NONE
    pyboy.memory[rs + 10] = 0
    pyboy.memory[rs + 12] = pyboy.memory[rs + 13] = 0
    pyboy.memory[rs + 17] = 0
    pyboy.memory[rs + 18] = pyboy.memory[rs + 19] = 0
    pyboy.memory[rs + 20] = 0
    pyboy.memory[rs + 21] = pyboy.memory[rs + 22] = 0
    # The fixture rewinds a live next-stage foyer to the preceding defeated
    # boss counter. Foyers are scrolling fields now, while the old boss exit
    # remains a compact arena; normalize that synthetic source geometry before
    # taking its real south-door transaction.
    normalize_compact_source(pyboy, addrs)
    for i in range(32):
        entity = entities + i * 28
        if pyboy.memory[entity] == 2:
            pyboy.memory[entity] = pyboy.memory[entity + 1] = 0
    pyboy.memory[tilemap + (ROOM_H - 1) * ROOM_W + 9] = BGT_DOOR
    pyboy.memory[tilemap + (ROOM_H - 1) * ROOM_W + 10] = BGT_DOOR
    source_tiles = bytes(
        pyboy.memory[tilemap + i] for i in range(ROOM_W * ROOM_H)
    )
    put16(pyboy, player + 9, 72)
    put16(pyboy, player + 11, 120)
    pyboy.button_press("down")
    try:
        for _ in range(120):
            pyboy.tick()
            if pyboy.memory[rs + 17]:
                break
    finally:
        pyboy.button_release("down")
    expected_screen = riftwild_return_screen(after_stage)
    if (not pyboy.memory[rs + 17]
            or pyboy.memory[rs + 18] != expected_screen
            or pyboy.memory[rs + 1] != target):
        raise RuntimeError(f"could not enter Riftwild after stage {after_stage}")
    # world_mode flips as soon as the threshold transaction begins. The old
    # compact boss tilemap can remain stable and LCD-visible for several
    # frames after that flag, especially under Normal's larger population;
    # never publish it as a completed Riftwild checkpoint.
    for _ in range(240):
        if (pyboy.memory[addrs["_room_world_width"]] == 248
                and pyboy.memory[addrs["_room_world_height"]] == 248):
            break
        pyboy.tick()
    else:
        raise RuntimeError("Riftwild transaction never installed wide bounds")
    settle_room(pyboy, tilemap, reject_tiles=source_tiles)
    pyboy.memory[player + 2] = pyboy.memory[player + 1]
    return target


BOOT_STAGE_CLOCK = 181


def boot_to_stage(rom: Path, addrs: dict[str, int], stage: int,
                  difficulty: str, class_id: int,
                  arrival: bool = False,
                  full_art: bool = False) -> tuple[PyBoy, io.BytesIO, int]:
    """Enter a qualified stage through the live cartridge's dungeon gate.

    ``full_art`` boots a Wolfkin fixture on the L4 max-Will clock
    (quintra_maxwill.py); the checkpoints keep the run's own level."""
    rs, player = addrs["_run_state"], addrs["_player"]
    entities, tilemap = addrs["_entities"], addrs["_room_tilemap"]
    pyboy, ram = new_emulator(rom)
    pyboy.tick(240)
    pyboy.button("start")
    pyboy.tick(30)
    for _ in range(class_id):
        pyboy.button("down")
        pyboy.tick(8)
    if difficulty == "easy":
        pyboy.button("select")
        pyboy.tick(8)
    # The run's RNG state comes from loop_frame_counter at this A. Pin it to
    # main's value (measured on beta89 menus: 181, +6 per class step, +6 on
    # easy), so a branch whose menus spend a loop pass more or less still
    # builds the same fixtures (#572).
    counter = addrs.get("_loop_frame_counter")
    if counter is not None:
        clock = (BOOT_STAGE_CLOCK + 6 * class_id
                 + (6 if difficulty == "easy" else 0))
        pyboy.memory[counter] = clock & 0xFF
        pyboy.memory[counter + 1] = clock >> 8
    pyboy.button_press("a")
    pyboy.tick(6)
    pyboy.button_release("a")
    from quintra_vignettes import mute_after_class_select
    if full_art:
        from quintra_maxwill import settle_full_art
        mute_after_class_select(pyboy, rom)
        settle_full_art(pyboy, rom, 90)
    else:
        mute_after_class_select(pyboy, rom, settle=90)

    target = stage_entry_room(stage)
    # The world gate now places the seeded entry rather than incrementing
    # this counter. Room 0 cannot subtract in a u8 fixture.
    pyboy.memory[rs + 1] = 10 if target == 0 else target - 1
    for i, byte in enumerate((0x51A6D00D).to_bytes(4, "little")):
        pyboy.memory[rs + 2 + i] = byte
    pyboy.memory[rs + 11] = stage
    pyboy.memory[rs + 12] = 0
    pyboy.memory[rs + 13] = 0
    put16(pyboy, rs + 23, (1 << stage) - 1)
    pyboy.memory[rs + 17] = 1
    pyboy.memory[rs + 18] = riftwild_gate_screen(stage)
    # This developer fixture begins after the leg's mandatory Warden fight.
    step = 0 if stage == 0 else (stage - 1) % 3
    pyboy.memory[rs + 47] = 0x80 | (1 << (2 + step))
    pyboy.memory[rs + 19] = 0
    pyboy.memory[rs + 20] = 0
    pyboy.memory[rs + 21] = pyboy.memory[rs + 22] = 0
    pyboy.memory[rs + 25] = 0
    pyboy.memory[rs + 26] = 1 if difficulty == "easy" else 0
    apply_prior_progression(pyboy, rs, player, stage, arrival)
    apply_typical_build(pyboy, player, stage)
    for i in range(32):
        entity = entities + i * 28
        if pyboy.memory[entity] == 2:
            pyboy.memory[entity] = pyboy.memory[entity + 1] = 0
    put16(pyboy, player + 9, 72)
    put16(pyboy, player + 11, 60)
    pyboy.memory[tilemap + 9 * ROOM_W + 10] = BGT_PORTAL

    for _ in range(90):
        pyboy.tick()
        if pyboy.memory[rs + 1] == target and not pyboy.memory[rs + 17]:
            break
    if pyboy.memory[rs + 1] != target or pyboy.memory[rs + 17]:
        pyboy.stop(save=False)
        raise RuntimeError(f"could not enter stage {stage + 1} ({difficulty})")
    # A real Riftwild gate now pauses on the region-authored stage card.
    # Developer checkpoints begin after that skippable presentation so they
    # remain immediate gameplay fixtures rather than modal UI saves.
    screen = addrs["_loop_current_screen"]
    for _ in range(180):
        if pyboy.memory[screen] == SCREEN_DIALOG:
            break
        pyboy.tick()
    if pyboy.memory[screen] != SCREEN_DIALOG:
        pyboy.stop(save=False)
        raise RuntimeError(f"stage {stage + 1} entry card did not appear")
    pyboy.tick(30)
    pyboy.button_press("a")
    for _ in range(30):
        pyboy.tick()
        if pyboy.memory[screen] == SCREEN_ROOM:
            break
    pyboy.button_release("a")
    if pyboy.memory[screen] != SCREEN_ROOM:
        pyboy.stop(save=False)
        raise RuntimeError(f"stage {stage + 1} entry card did not dismiss")
    # Dungeon foyers may be full scrolling fields. Their camera legitimately
    # follows the centered live spawn instead of returning SCX/SCY to zero;
    # only compact entries use the old normalized-scroll publication rule.
    settle_room(
        pyboy,
        tilemap,
        normalize_scroll=not bool(
            pyboy.memory[addrs["_procgen_current_room_is_large"]]),
    )
    return pyboy, ram, target


def marked_gate_visible(pyboy: PyBoy) -> bool:
    """True when the 16x16 skull seal is in the live BG map.

    The cue is a VRAM overlay (the logical tilemap stays doors). A
    compact 20x18 peek at 0x9800 is too early and too small: settle_room
    returns once the logical map and scroll are stable, which can be
    tens of frames before room_draw_tilemap blits the seal, and a
    wide-room door can sit past column 19 (#205).
    """
    base = 0x9C00 if pyboy.memory[0xFF40] & 0x08 else 0x9800
    # Bank 0 explicitly: the game's VBK may sit on attributes mid-upload.
    visible = vram(pyboy, 0, base, base + 32 * 32)
    return all(tile in visible for tile in range(
        BGT_BOSS_GATE_L, BGT_BOSS_GATE_L + 4))


def wait_for_marked_gate(pyboy: PyBoy, limit: int = 120,
                         required: bool = True) -> bool:
    if marked_gate_visible(pyboy):
        return True
    for _ in range(limit):
        pyboy.tick()
        if marked_gate_visible(pyboy):
            return True
    if required:
        raise RuntimeError("sanctuary marked gate never appeared in VRAM")
    return False


def verify_state(rom: Path, addrs: dict[str, int], path: Path,
                 stage: int, room: int, difficulty: str,
                 checkpoint: str, class_id: int) -> None:
    """Prove a published checkpoint is immediately playable after restore."""
    rs, player = addrs["_run_state"], addrs["_player"]
    screen = addrs["_loop_current_screen"]
    pyboy, ram = new_emulator(rom)
    with path.open("rb") as saved:
        pyboy.load_state(saved)
    is_riftwild = checkpoint == "riftwild"
    is_court = checkpoint == "court"
    world_width = pyboy.memory[addrs["_room_world_width"]]
    world_height = pyboy.memory[addrs["_room_world_height"]]
    checks = {
        "room": pyboy.memory[rs + 1] == room,
        "stage": pyboy.memory[rs + 11] == stage,
        "world_context": bool(pyboy.memory[rs + 17]) == is_riftwild,
        "screen": pyboy.memory[screen] == SCREEN_ROOM,
        "alive": pyboy.memory[player + 2] > 0,
        "difficulty": pyboy.memory[rs + 26] == (difficulty == "easy"),
        "champion": pyboy.memory[player] == class_id,
        "x": 0 <= (pyboy.memory[player + 9] | pyboy.memory[player + 10] << 8)
             <= world_width - 16,
        "y": 0 <= (pyboy.memory[player + 11] | pyboy.memory[player + 12] << 8)
             <= world_height - 16,
    }
    if checkpoint == "riftwild":
        entities = addrs["_entities"]
        seen = (
            pyboy.memory[rs + 21] | pyboy.memory[rs + 22] << 8,
            pyboy.memory[rs + 48], pyboy.memory[rs + 49],
            pyboy.memory[rs + 50],
        )
        checks["post_boss_room"] = room == STAGE_BOSS_ROOM[stage - 1]
        arrival = riftwild_return_screen(stage)
        checks["arrival_screen"] = pyboy.memory[rs + 18] == arrival
        expected_seen = [0, 0, 0, 0]
        if arrival < 16:
            expected_seen[0] = 1 << arrival
        elif arrival < 24:
            expected_seen[1] = 1 << (arrival - 16)
        elif arrival < 32:
            expected_seen[2] = 1 << (arrival - 24)
        else:
            expected_seen[3] = 1 << (arrival - 32)
        checks["fresh_fog"] = seen == tuple(expected_seen)
        checks["no_giant"] = not any(
            pyboy.memory[entities + i * 28] == 2
            and pyboy.memory[entities + i * 28 + 1] & 1
            and pyboy.memory[entities + i * 28 + 17] == 1
            and pyboy.memory[entities + i * 28 + 20] & 1
            for i in range(32))
    elif checkpoint == "boss":
        entities = addrs["_entities"]
        checks["live_boss"] = any(
            pyboy.memory[entities + i * 28] == 2
            and pyboy.memory[entities + i * 28 + 1] & 1
            and pyboy.memory[entities + i * 28 + 17] == 1
            and pyboy.memory[entities + i * 28 + 20] & 1
            for i in range(32))
    elif checkpoint == "court":
        checks["court_room"] = room == STAGE_START[stage] + 5
        checks["large_role"] = bool(
            pyboy.memory[addrs["_procgen_current_room_is_large"]])
        checks["wide"] = world_width == 248
        checks["deep"] = world_height == 248
        checks["dungeon_context"] = not pyboy.memory[rs + 17]
    elif checkpoint == "sanctuary":
        entities = addrs["_entities"]
        checks["sanctuary_room"] = room == STAGE_BOSS_ROOM[stage] - 1
        checks["safe"] = not any(
            pyboy.memory[entities + i * 28] == 2
            and pyboy.memory[entities + i * 28 + 1] & 1
            for i in range(32))
        checks["full_hp"] = pyboy.memory[player + 2] == pyboy.memory[player + 1]
        checks["full_mp"] = pyboy.memory[player + 4] == pyboy.memory[player + 3]
        checks["sigil"] = bool((pyboy.memory[rs + 23]
                                 | pyboy.memory[rs + 24] << 8) & (1 << stage))
        # A spatial dungeon can approach its last snake cell from either of
        # two reciprocal edges. Verify the complete projected seal anywhere
        # on the visible BG rather than assuming every threshold is north.
        # Wait out the same post-settle blit the generator now requires,
        # then accept the seal anywhere on the 32x32 BG map.
        # Do not raise here: a waived marked_gate check must still record.
        checks["marked_gate"] = wait_for_marked_gate(pyboy, required=False)
    elif checkpoint == "village":
        checks["village_room"] = room in VILLAGE_ROOM.values()
        checks["arrival_square"] = pyboy.memory[rs + 19] == 0
        checks["safe"] = not any(
            pyboy.memory[addrs["_entities"] + i * 28] == 2
            and pyboy.memory[addrs["_entities"] + i * 28 + 1] & 1
            for i in range(32))
    pyboy.stop(save=False)
    failed = [name for name, ok in checks.items() if not ok]
    # Balance sweeps only need the boss/entry fixtures. A named presentation
    # check (for example the known marked_gate sanctuary seal) may be
    # downgraded to a warning instead of discarding the whole stage.
    waived = set(filter(None, os.environ.get(
        "QUINTRA_STATE_WAIVE_CHECKS", "").split(",")))
    if failed and set(failed) <= waived:
        print(f"[stage-states] WARNING {path.name}: waived {', '.join(failed)}")
        failed = []
    if failed:
        raise RuntimeError(f"{path.name}: unplayable checkpoint ({', '.join(failed)})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--build", choices=("guaranteed", "typical", "strong"), default="guaranteed",
                        help="typical: the stat model's median build per stage (#1268); strong: its "
                             "90th percentile, with every heart container a region holds (#1997)")
    parser.add_argument("--model-root", type=Path,
                        help="source tree the stat model reads (default: this one)")
    parser.add_argument("--model-header", type=Path,
                        help="stat_curve.h for a tree that has none (main before #1268)")
    parser.add_argument("--out", type=Path, default=ROOT / "tmp/stage-states")
    parser.add_argument("--stage", type=int, action="append", dest="stages",
                        help="human stage number (1 through 9); repeatable")
    parser.add_argument("--difficulty", choices=("normal", "easy"), action="append",
                        help="mode to generate; repeatable (default: both)")
    parser.add_argument("--champion", choices=CHAMPIONS, action="append",
                        help="champion to generate; repeatable (default: all five)")
    args = parser.parse_args()
    args.rom = args.rom.resolve()
    select_rom_topology(args.rom)
    global TYPICAL_BUILD, STRONG_HEARTS
    if args.build == "strong":
        STRONG_HEARTS = True
        TYPICAL_BUILD = load_typical_build(args.model_root, args.model_header, 0.9)
    elif args.build == "typical":
        TYPICAL_BUILD = load_typical_build(args.model_root, args.model_header)
    stages = args.stages or list(range(1, 10))
    difficulties = args.difficulty or ["normal", "easy"]
    champions = args.champion or list(CHAMPIONS)
    if any(stage < 1 or stage > 9 for stage in stages):
        parser.error("--stage must be between 1 and 9")

    addrs = symbol_addresses(args.rom)
    args.out.mkdir(parents=True, exist_ok=True)
    records = []
    for champion in dict.fromkeys(champions):
        class_id = CHAMPIONS.index(champion)
        for number in sorted(set(stages)):
            for difficulty in dict.fromkeys(difficulties):
                stage = number - 1
                pyboy, ram, room = boot_to_stage(
                    args.rom, addrs, stage, difficulty, class_id)
                suffix = "" if difficulty == "normal" else "-easy"
                for checkpoint in ("entry", "court", "sanctuary", "boss"):
                    if checkpoint == "court":
                        room = advance_to_court(pyboy, addrs, stage)
                    elif checkpoint == "sanctuary":
                        # A court may finish with nonzero two-axis camera and
                        # wide source bounds. Start a fresh real stage entry
                        # before routing the independent sanctuary fixture so
                        # no synthetic ordinary threshold is interpreted as
                        # the retained court's far edge.
                        pyboy.stop(save=False)
                        pyboy, ram, room = boot_to_stage(
                            args.rom, addrs, stage, difficulty, class_id)
                        room = advance_to_sanctuary(pyboy, addrs, stage)
                    elif checkpoint == "boss":
                        room = advance_to_boss(pyboy, addrs, stage)
                    state_path = args.out / (
                        f"quintra-stage-{number:02d}-{checkpoint}-"
                        f"{champion}{suffix}.pyboy")
                    temp_path = state_path.with_suffix(state_path.suffix + ".tmp")
                    with temp_path.open("wb") as saved:
                        pyboy.save_state(saved)
                    temp_path.replace(state_path)
                    verify_state(args.rom, addrs, state_path, stage, room,
                                 difficulty, checkpoint, class_id)
                    records.append({
                        "stage": number,
                        "room_counter": room,
                        "difficulty": difficulty,
                        "checkpoint": checkpoint,
                        "class_id": class_id,
                        "champion": champion,
                        "file": state_path.name,
                        "sha256": sha256(state_path),
                    })
                    print(f"[stage-states] {champion} stage {number} "
                          f"{difficulty} {checkpoint}: {state_path}")
                pyboy.stop(save=False)

        # Direct outdoor arrivals make the Zelda/Ultima traversal and its
        # compact Compass testable without first replaying a Colossus. There
        # is no post-final Riftwild: stage nine correctly enters the ending.
        for after_stage in range(1, 9):
            if after_stage not in stages:
                continue
            for difficulty in dict.fromkeys(difficulties):
                # The next-stage boot gives this fixture the exact relic/stat
                # curve and bosses_beaten value earned after the requested
                # boss; advance_to_riftwild then crosses the real old boss exit.
                pyboy, ram, _ = boot_to_stage(
                    args.rom, addrs, after_stage, difficulty, class_id,
                    arrival=True)
                room = advance_to_riftwild(pyboy, addrs, after_stage)
                suffix = "" if difficulty == "normal" else "-easy"
                state_path = args.out / (
                    f"quintra-riftwild-after-stage-{after_stage:02d}-"
                    f"{champion}{suffix}.pyboy")
                temp_path = state_path.with_suffix(state_path.suffix + ".tmp")
                with temp_path.open("wb") as saved:
                    pyboy.save_state(saved)
                temp_path.replace(state_path)
                verify_state(args.rom, addrs, state_path, after_stage, room,
                             difficulty, "riftwild", class_id)
                records.append({
                    "stage": after_stage + 1,
                    "after_stage": after_stage,
                    "room_counter": room,
                    "difficulty": difficulty,
                    "checkpoint": "riftwild",
                    "class_id": class_id,
                    "champion": champion,
                    "file": state_path.name,
                    "sha256": sha256(state_path),
                })
                print(f"[stage-states] {champion} Riftwild after stage "
                      f"{after_stage} {difficulty}: {state_path}")
                pyboy.stop(save=False)

        # Two explicit civic checkpoints answer the human-testing question
        # "put me at the village" without forcing a stage/boss state to stand
        # in for a different context. STAGE=3/6 still selects the pre-village
        # boss; CHECKPOINT=village selects the following arrival square.
        for after_stage in (3, 6):
            if after_stage not in stages:
                continue
            for difficulty in dict.fromkeys(difficulties):
                pyboy, ram, _ = boot_to_stage(
                    args.rom, addrs, after_stage, difficulty, class_id)
                room = advance_to_village(pyboy, addrs, after_stage)
                suffix = "" if difficulty == "normal" else "-easy"
                state_path = args.out / (
                    f"quintra-village-after-stage-{after_stage:02d}-"
                    f"{champion}{suffix}.pyboy")
                temp_path = state_path.with_suffix(state_path.suffix + ".tmp")
                with temp_path.open("wb") as saved:
                    pyboy.save_state(saved)
                temp_path.replace(state_path)
                verify_state(args.rom, addrs, state_path, after_stage, room,
                             difficulty, "village", class_id)
                records.append({
                    "stage": after_stage + 1,
                    "after_stage": after_stage,
                    "village": after_stage // 3,
                    "room_counter": room,
                    "difficulty": difficulty,
                    "checkpoint": "village",
                    "class_id": class_id,
                    "champion": champion,
                    "file": state_path.name,
                    "sha256": sha256(state_path),
                })
                print(f"[stage-states] {champion} village {after_stage // 3} "
                      f"after stage {after_stage} {difficulty}: {state_path}")
                pyboy.stop(save=False)

    manifest = {
        "format": "PyBoy save_state",
        "pyboy_version": version("pyboy"),
        "rom": args.rom.name,
        "rom_sha256": sha256(args.rom),
        "seed": "0x51A6D00D",
        "progression": "deterministic prior-boss reward curve",
        "states": records,
    }
    manifest_path = args.out / "manifest.json"
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    temp_manifest.replace(manifest_path)
    print(f"[stage-states] verified {len(records)} external PyBoy checkpoint(s)")


if __name__ == "__main__":
    main()
