#!/usr/bin/env python3
"""Run a controller-only Quintra pilot and save a new state every five minutes."""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import os
import re
from collections import deque
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

import pilot_puzzles
from quintra_pyboy_env import (
    ACTION_A, ACTION_B, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP,
    DEFAULT_ROM, ROOM_WIDE_H, ROOM_WIDE_W, QuintraPyBoyEnv,
)


ROOT = Path(__file__).resolve().parent.parent
ROOM_W, ROOM_H = 20, 17
SCREEN_ROOM = 5
SCREEN_DIALOG = 10
DIR_ACTIONS = (ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT)
# Mirror of room_tile_walkable (room_world.c); test_pilot_walkable.py pins
# the two sets equal. 111..122 are the note plates and the pressed switch,
# 96/105..107 Riftwild flower, mud, sand and snow (lane 5 QA: the pilot read
# them as walls), 40..54 Hexa's body art (#861: left out, every limb sat
# inside a wall and three kits timed out at full Hexa HP), 55..63 the
# screen-scale Colossus projections.
WALKABLE = {1, 3, 7, *range(9, 21), 23, 26, 27, 31, 33, 34, 35, 36,
            *range(40, 55), *range(55, 64), 96, *range(105, 108),
            *range(111, 124)}   # notes, pressed switch, dormant source
FULL_BODY_BLOCKERS = {21, 25, 28, 29, 30}
ENTRY_STATE_RE = re.compile(
    r"quintra-stage-(\d{2})-entry-([a-z]+)(-easy)?\.pyboy$")


# WAYGEAR_TILE_PASSABLE (game/waygear.h): gate tiles the hero crosses with
# an innate ability or owned waygear. The cart applies it to the hero's own
# movement only (room_collision.c masked_walkable, room.c is_walkable_at);
# shots still stop on them, so firing lanes keep WALKABLE (#893).
GATE_BOULDER, GATE_WATER, GATE_CHASM, GATE_THORNS, GATE_VENT = 100, 101, 102, 103, 104
WILD_WATER, WILD_HOLE = 97, 108


def passable_gates(class_id: int, owned: int) -> set[int]:
    gates: set[int] = set()
    if class_id == 1 or owned & 1:
        gates.add(GATE_BOULDER)
    if class_id == 3 or owned & 2:
        gates |= {GATE_WATER, WILD_WATER}
    if class_id == 2 or owned & 4:
        gates |= {GATE_CHASM, WILD_HOLE}
    if class_id == 0:
        gates.add(GATE_THORNS)
    if class_id == 4:
        gates.add(GATE_VENT)
    return gates


# Movement walkability for the hero being piloted; controller_action sets it
# each beat from the observation. Plain WALKABLE until then.
_move = {"walkable": WALKABLE}

# Floor tiles the hero can stand on but that hurt (#1062): BGT_SPIKES costs a
# half-heart per touch. They stay in WALKABLE (qa_sweep's tile checks; shots
# cross them), but the pilot's own movement treats them as walls, so routes,
# kiting and dodges go round. The pilot walked the Stage Reaper Hunt's spike
# jaws in Ember room 56 and lost 52 of 178 HP there; with spikes closed, its
# seeded Normal deaths there fell from 10 to 5 of 15. A hero already standing
# on one gets them back for that beat, so it can always step off.
HAZARD_FLOOR = {31}
HAZARD_FLOOR_AS = 31             # BGT_SPIKES: how a floor patch (#1659) or a thorn reads
THORN_TILE = 107   # BGT_THORN == BGT_WILD_SNOW (render/tiles.h)
# observation_grid's per-tile map, by raw tile byte: the collision id alone,
# or (#1495) with a dungeon thorn as hazard floor. A thorn bloom's ring borrows
# the Riftwild snow id, which is walkable ground only in the Riftwild; in a
# dungeon room it is always a thorn (trap_thorn.c). One table lookup, since
# the pilot builds the grid ~270 times a frame: a second pass over the tiles
# cost the balance smokes 1.6x the CPU.
_TILE_IDS = tuple(tile & 0x7F for tile in range(256))
_DUNGEON_TILE_IDS = tuple(HAZARD_FLOOR_AS if tile == THORN_TILE else tile
                          for tile in _TILE_IDS)
# Firing lanes leave hazard floor out too. The cart's shots do cross spikes,
# but a firing pose whose lane ran across a spike column held Vespine
# shuttling beside the column for good (Ember room 55, seed 0xDEC13001: five
# poses, 400 frames); without such lanes it walks round to a clear one.
SHOT_LANE_TILES = WALKABLE - HAZARD_FLOOR
# #1480: the Kiln King's body is BG art over plain floor. To the pilot its
# cells are no floor (a 64x48 contact hazard to route round), but shots fly
# over them: kiln_lane_clear decides which brick stops a shot.
KILN_BODY_AS = 126
# #1595: a standing huge boss's statue (GOLEM_STATUE_BOX), for the cart-only
# grid: BGT_WALL stops the feet probes and, like the statue, no body probe.
STATUE_WALL_AS = 2
SHOT_LANE_TILES = SHOT_LANE_TILES | {KILN_BODY_AS}


def move_walkable(obs: dict, gates: set[int]) -> set[int]:
    """The tile set this beat's movement may enter: WALKABLE plus the hero's
    passable gates, less HAZARD_FLOOR unless the feet-box centre (x + 8,
    y + 12), room.c's hazard point, is already on one (then any way off)."""
    walkable = (WALKABLE | gates) - HAZARD_FLOOR
    tiles, room_w, room_h = observation_grid(obs)
    fx, fy = (obs["x"] + 8) // 8, (obs["y"] + 12) // 8
    if (0 <= fx < room_w and 0 <= fy < room_h
            and tiles[fy * room_w + fx] in HAZARD_FLOOR):
        walkable |= HAZARD_FLOOR
    return walkable


def raw_grid(obs: dict, ids: tuple[int, ...] = _TILE_IDS
             ) -> tuple[list[int], int, int]:
    """The room's tiles as the cart has them (mapped through `ids`), before
    observation_grid marks the warning floor."""
    world = obs.get("world_tiles", [])
    width = max(ROOM_W, obs.get("world_width", ROOM_W * 8) // 8)
    height = max(ROOM_H, obs.get("world_height", ROOM_H * 8) // 8)
    if len(world) == width * height:
        return [ids[tile] for tile in world], width, height
    # Compatibility with older recorded observations and compact unit fixtures.
    return [ids[tile] for tile in obs["tiles"]], ROOM_W, ROOM_H


def observation_grid(obs: dict, overlays: bool = True) -> tuple[list[int], int, int]:
    """Return the complete public collision field carried by an observation.

    #1227: a Stage 6 fading-floor panel showing its gold warning plate reads
    as HAZARD_FLOOR here (fading_plate_cells), so routes, stances and kiting
    go round it like spikes. #1495: so does a moving hole in its warning
    (hole_warning_cells).

    The warning floor, the Hydra coil, Hexa's limbs and the Kiln King's body
    are the pilot's own keep-out cells, painted over floor the cart walks.
    overlays=False leaves them out: the cart's collision alone, which is what
    qa_sweep's in_wall test must judge (#1595). The cart's collision includes
    a standing huge boss's statue box (statue_box), drawn to VRAM only, so
    that is painted as wall instead: it stops the feet probes as
    GOLEM_STATUE_BOX does, and no body probe."""
    ids = _DUNGEON_TILE_IDS if overlays and not obs.get("world_mode") else _TILE_IDS
    tiles, width, height = raw_grid(obs, ids)
    # #1741: the Sun Golem's pillars are walls the hero's own shots pass.
    for bx, by, bw, bh in obs.get("pillar_boxes", ()):
        for cy in range(by, min(by + bh, height)):
            for cx in range(bx, min(bx + bw, width)):
                tiles[cy * width + cx] = KILN_BODY_AS if overlays else STATUE_WALL_AS
    if not overlays:
        box = obs.get("statue_box")
        if box:
            bx, by, bw, bh = box
            for cy in range(by, min(by + bh, height)):
                for cx in range(bx, min(bx + bw, width)):
                    tiles[cy * width + cx] = STATUE_WALL_AS
        return tiles, width, height
    for cx, cy in warning_floor_cells(obs, tiles, width, height):
        tiles[cy * width + cx] = FADING_PLATE_AS
    for cx, cy in hydra_coil_cells(obs, width, height):
        tiles[cy * width + cx] = HYDRA_COIL_AS
    for cx, cy in hexa_limb_cells(obs, width, height):
        tiles[cy * width + cx] = HYDRA_COIL_AS
    for cx, cy in kiln_body_cells(obs, width, height):
        tiles[cy * width + cx] = KILN_BODY_AS
    # #1659: a boss_floor patch (warning or live) is hazard floor, as spikes:
    # routes go round it and a hero already on one may step any way off.
    for tx, ty, w, h, _kind in obs.get("floor_patches", ()):
        for cy in range(ty, min(ty + h, height)):
            for cx in range(tx, min(tx + w, width)):
                if tiles[cy * width + cx] in WALKABLE:
                    tiles[cy * width + cx] = HAZARD_FLOOR_AS
    return tiles, width, height


def kiln_body_cells(obs: dict, width: int, height: int) -> list[tuple[int, int]]:
    """#1480: the Kiln King's hurt box as tiles. kiln.c body_touches_player
    hurts a hero centre in x+4..x+60, y+12..y+46; the aligned pose of cell
    (x, y) has its centre at (8x+6, 8y+4) and its feet on columns x, x+1,
    so the tiles under columns tx+1..tx+6, rows ty+1..ty+5 keep every such
    pose out (and leave the body's 4 px rim, where a hero squeezed against a
    wall may stand, open)."""
    box = next((h["kiln_box"] for h in obs.get("hostiles", []) if "kiln_box" in h), None)
    if box is None:
        return []
    tx, ty = box[0] // 8, box[1] // 8
    return [(cx, cy) for cy in range(ty + 1, ty + 6) for cx in range(tx + 1, tx + 7)
            if cx < width and cy < height]


def kiln_escape(obs: dict, box: tuple) -> int:
    """Step out of the Kiln King's hurt box (a lurch or a charge can end
    beside the hero, a knockback can throw it in): toward the nearest edge."""
    bx, by = box
    cx, cy = obs["x"] + 8, obs["y"] + 12
    if not (bx + 2 <= cx < bx + 62 and by + 10 <= cy < by + 48):
        return 0
    exits = ((cx - bx, ACTION_LEFT), (bx + 64 - cx, ACTION_RIGHT),
             (by + 48 - cy, ACTION_DOWN), (cy - by, ACTION_UP))
    for _, pad in sorted(exits):
        dx, dy = pad_delta(pad)
        if pose_open(obs, obs["x"] + dx, obs["y"] + dy):
            return pad
    return 0


# #1300 step 4: Hexa's limbs are no targets but their 24x24 boxes hurt on
# touch (hexa_touches_player), and the whole sanctum is floor to the cart.
# The router planned through a head, evade_filter refused the step, and the
# pilot stood still for 8 minutes with the last brood across the sanctum
# (bot Wolfkin seed 1). A cell whose hero pose (x*8-2, y*8-8) puts the
# hurtbox (+5..+11, +9..+15) on a limb's box is a wall to the pilot.
HEXA_LIMB_HALF = 12


def hexa_limb_cells(obs: dict, width: int, height: int) -> list[tuple[int, int]]:
    core = next((h for h in obs.get("hostiles", []) if "hexa_limbs" in h), None)
    if core is None:
        return []
    cells = []
    for lx, ly in core["hexa_limbs"]:
        for cy in range(height):
            hy = cy * 8 - 8 + 9
            if hy + 6 <= ly - HEXA_LIMB_HALF or hy >= ly + HEXA_LIMB_HALF:
                continue
            for cx in range(width):
                hx = cx * 8 - 2 + 5
                if hx + 6 <= lx - HEXA_LIMB_HALF or hx >= lx + HEXA_LIMB_HALF:
                    continue
                cells.append((cx, cy))
    return cells


# #1391: the huge Hydra's coil (hydra_huge_gen.c, drawn at tile (8, 1)) is a
# body while the Hydra lives (#1352): a hero whose sprite overlaps its art
# takes half a hit. The game's wall box only stops the hero's feet (y+8..15)
# above y 48, so a hero at y 40..46 under the coil stood in the art and was
# hurt there again and again, as the pilot was: 9-12 of its 12 HP in the
# Normal stage-8 boss tasks. Its cells (rows 1-2: tile columns 11-16, rows
# 3-5: 10-17) and the row under it are walls to the pilot, so the feet stay
# at y >= 56 and the sprite clear of the art.
HYDRA_COIL_AS = 2                    # BGT_WALL
HYDRA_COIL_ROWS = ((1, 11, 16), (2, 11, 16), (3, 10, 17), (4, 10, 17),
                   (5, 10, 17), (6, 10, 17),
                   # #1659: feet row 7 too, so the sprite top stays clear
                   # of row 5's art; a step up or down dodges the tell now,
                   # and that step sent the pilot there.
                   (7, 9, 18))


def hydra_coil_cells(obs: dict, width: int, height: int) -> list[tuple[int, int]]:
    if not any("hydra_heads" in h for h in obs.get("hostiles", [])):
        return []
    return [(cx, cy) for cy, x0, x1 in HYDRA_COIL_ROWS if cy < height
            for cx in range(x0, x1 + 1) if cx < width]


def hydra_coil_escape(obs: dict) -> int:
    """Step down off the Hydra's coil. A head's knockback can throw the hero
    into the walled cells (Wolfkin, Normal stage 8: from y 61 to 40, 21 px).
    From there every pad's simulated path starts in a wall, so evasion found
    nothing to choose and held Up into the coil until its i-frames ran out.
    The way out is down, away from the body above."""
    return ACTION_DOWN if on_hydra_coil(obs, obs["x"], obs["y"]) else 0


def on_hydra_coil(obs: dict, px: int, py: int) -> bool:
    """The hero's sprite at (px, py) overlaps the coil's walled cells."""
    return any(px + 2 < cx * 8 + 8 and px + 13 >= cx * 8
               and py + 1 < cy * 8 + 8 and py + 15 >= cy * 8
               for cx, cy in hydra_coil_cells(obs, 255, 255))


def onto_hydra_coil(obs: dict, pad: int, travel: int = 4) -> bool:
    """Does `pad` carry the hero from outside the coil into it within
    `travel` px? A knockback can leave the hero beside the coil, above the
    rows the planner uses; a chase of the head below then walked sideways
    into the body (Picsean, Normal stage 8: x 152 to 141 at y 40, 3 HP)."""
    px, py = obs["x"], obs["y"]
    if on_hydra_coil(obs, px, py):
        return False
    dx, dy = pad_delta(pad)
    return any(on_hydra_coil(obs, px + dx * k, py + dy * k)
               for k in range(1, travel + 1))


# #1227: Stage 6's fading floor (STAGE_EVENT_FADING_FLOOR). Its eight panels
# (stage_event_prepare_fading, stage_event_hazards.c) turn into BGT_SWITCH
# warning plates, hold 60 frames (80 with the Gloam Lamp), then drop to
# BGT_VOID two frames apart; a hero whose feet centre is on one falls, from
# any HP. The pilot routed onto the plates as plain floor (33 is WALKABLE,
# also the puzzle pressure plate) and fell twice from full HP in lane1's
# QA sweep. Mirror of the panel cells: rows 7 and 10, columns 4/12/20/27 in
# a wide room, 4/7/12/15 in a compact one.
STAGE_EVENT_FADING_FLOOR = 4
BGT_SWITCH = 33
FADING_PLATE_AS = 31          # HAZARD_FLOOR's tile: kept off, stepped off


def fading_panel_cells(world_width: int) -> list[tuple[int, int]]:
    xs = (4, 12, 20, 27) if world_width > ROOM_W * 8 else (4, 7, 12, 15)
    return [(x, y) for y in (7, 10) for x in xs]


def fading_plate_cells(obs: dict, tiles: list[int], width: int,
                       height: int) -> list[tuple[int, int]]:
    """The fading-floor panels showing a warning plate right now."""
    if obs.get("stage_event_kind", 0) != STAGE_EVENT_FADING_FLOOR:
        return []
    return [(x, y) for x, y in fading_panel_cells(obs.get("world_width", ROOM_W * 8))
            if x < width and y < height and tiles[y * width + x] == BGT_SWITCH]


# #1495: floors with holes (trap_holes.c, #1379). Loose floor cracks under the
# feet (BGT_CRACKING, a hit click) and falls away CRUMBLE_CRACK_PASSES later;
# a trapdoor shows BGT_HATCH_WARN (a tick) before it opens. A hero who steps
# off lives. WALKABLE has both tiles, so the pilot stood on a cracking cell
# firing at Shades until it fell from 14 HP (normal-sauran-s8-court seed 1,
# Bloodmoon room 165): every one of the lane 5 soak's three pit deaths.
BGT_CRACKING, BGT_HATCH_WARN = 42, 44
# #1548: a shut trapdoor (BGT_HATCH) opens on its own timer, shut -> warning
# -> open, whoever stands on it: safe to cross, not to stand on. It reads as
# warning floor too. Intact loose floor (BGT_CRUMBLE) only cracks under the
# feet, so routes may cross it, but no route to a firing pose or pickup pose
# ends on it while a firm one will do (prefer_firm). A lane that opens while
# the hero crosses it still stops the hero there: the cart cracks the cell at
# once and fading_escape (#1527) takes it off.
BGT_CRUMBLE, BGT_HATCH = 41, 43
HOLE_WARNING_TILES = {BGT_CRACKING, BGT_HATCH, BGT_HATCH_WARN}


def hole_warning_cells(obs: dict, tiles: list[int],
                       width: int) -> list[tuple[int, int]]:
    """The moving holes showing their warning in raw_grid's tiles: about to
    open, so a pit to the pilot already. Only a room with moving cells
    (hole_count) reads 42/44 so: elsewhere they are Hexa's body art."""
    if not obs.get("hole_count") or obs.get("world_mode"):
        return []
    return [(i % width, i // width) for i, tile in enumerate(tiles)
            if tile in HOLE_WARNING_TILES]


def crumble_cells(obs: dict, tiles: list[int], width: int) -> set[tuple[int, int]]:
    """#1548: intact loose floor in a room with moving cells. A goal cell
    (x, y) stands at pose (8x - 2, 8y - 8), whose feet centre is on tile
    (x, y): standing there starts the crack."""
    if not obs.get("hole_count") or obs.get("world_mode"):
        return set()
    return {(i % width, i // width) for i, tile in enumerate(tiles)
            if tile == BGT_CRUMBLE}


def prefer_firm(obs: dict, tiles: list[int], width: int,
                goals: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """#1548: the goal cells not on intact loose floor, or all of them when
    every one is."""
    loose = crumble_cells(obs, tiles, width)
    return (goals - loose) or goals if loose else goals


def warning_floor_cells(obs: dict, tiles: list[int], width: int,
                        height: int) -> list[tuple[int, int]]:
    """Floor about to drop away, in raw_grid's tiles: #1227's live fading
    plates and #1495's holes in their warning. The pilot leaves it
    (fading_escape) and keeps off it (onto_fading_plate)."""
    return (fading_plate_cells(obs, tiles, width, height)
            + hole_warning_cells(obs, tiles, width))


def fading_escape(obs: dict, walkable: set[int]) -> int:
    """#1227: a direction off a live warning plate under the feet centre, or 0.
    #1495: or off a moving hole in its warning (warning_floor_cells).

    move_walkable lets a hero on hazard floor move any way, which is enough
    for spikes; on a plate that is about to drop, the pilot must leave. Take
    the nearest edge whose neighbour tile is plain walkable floor."""
    raw, width, height = raw_grid(obs)
    fx, fy = obs["x"] + 8, obs["y"] + 12
    tx, ty = fx // 8, fy // 8
    if (tx, ty) not in warning_floor_cells(obs, raw, width, height):
        return 0
    tiles, width, height = observation_grid(obs)
    best = None
    for bit, dx, dy, dist in ((ACTION_LEFT, -1, 0, fx % 8 + 1),
                              (ACTION_RIGHT, 1, 0, 8 - fx % 8),
                              (ACTION_UP, 0, -1, fy % 8 + 1),
                              (ACTION_DOWN, 0, 1, 8 - fy % 8)):
        nx, ny = tx + dx, ty + dy
        if not (0 <= nx < width and 0 <= ny < height):
            continue
        tile = tiles[ny * width + nx]
        if tile in walkable and tile not in HAZARD_FLOOR:
            if best is None or dist < best[0]:
                best = (dist, bit)
    if best:
        return best[1]
    # #1495: a moving hole is a 2x2 cell, and a field joins several. On a
    # quarter whose outer neighbours are pit or wall and inner ones are the
    # cell's own cracking quarters, no single step lands on safe floor: walk
    # through the warning floor to the nearest safe tile instead.
    return _escape_path(tiles, width, height, tx, ty, walkable)


ESCAPE_DEPTH = 8              # tiles: past a 4x4 hole block with room


def _escape_path(tiles: list[int], width: int, height: int, tx: int, ty: int,
                 walkable: set[int]) -> int:
    """The first step of the shortest path from (tx, ty), through warning
    floor (HAZARD_FLOOR) but never a pit or a wall, to safe walkable floor;
    0 if there is none within ESCAPE_DEPTH tiles."""
    steps = ((ACTION_LEFT, -1, 0), (ACTION_RIGHT, 1, 0),
             (ACTION_UP, 0, -1), (ACTION_DOWN, 0, 1))
    seen = {(tx, ty)}
    frontier = [(tx, ty, 0)]
    for _ in range(ESCAPE_DEPTH):
        nxt = []
        for x, y, first in frontier:
            for bit, dx, dy in steps:
                nx, ny = x + dx, y + dy
                if not (0 <= nx < width and 0 <= ny < height) or (nx, ny) in seen:
                    continue
                seen.add((nx, ny))
                tile = tiles[ny * width + nx]
                if tile not in walkable:
                    continue
                if tile not in HAZARD_FLOOR:
                    return first or bit
                nxt.append((nx, ny, first or bit))
        frontier = nxt
    return 0


def floor_patch_escape(obs: dict, walkable: set[int]) -> int:
    """#1659: a direction off a boss_floor patch under the feet centre, or 0.

    A Blood Rain pool is aimed at the hero and warns 48 ticks; a person
    steps off. HAZARD_FLOOR keeps the pilot from walking onto a patch but
    lets it stand on one it was standing on, so take the first step of the
    shortest walk (a patch up to 4 tiles across) to a cell outside every
    patch.

    #1872: not into a boss's body while another way leads out. A mark under
    a hero beside The Unnamer walked them into him, in plain view."""
    patches = obs.get("floor_patches")
    if not patches:
        return 0
    shut = {bit for bit in DIR_ACTIONS
            if onto_shut_body(obs, bit, SHUT_BODY_WALK, ("harkstone", "body"))
            or onto_solid_body(obs, bit)}
    return (_patch_exit(obs, walkable, patches, shut)
            or (_patch_exit(obs, walkable, patches, set()) if shut else 0))


def _patch_exit(obs: dict, walkable: set[int], patches, shut: set[int]) -> int:
    """floor_patch_escape's walk, with no first step in `shut`."""
    cells = {(cx, cy) for tx, ty, w, h, _k in patches
             for cy in range(ty, ty + h) for cx in range(tx, tx + w)}
    fx, fy = obs["x"] + 8, obs["y"] + 12
    start = (fx // 8, fy // 8)
    if start not in cells:
        return 0
    tiles, width, height = observation_grid(obs)
    steps = ((ACTION_LEFT, -1, 0), (ACTION_RIGHT, 1, 0),
             (ACTION_UP, 0, -1), (ACTION_DOWN, 0, 1))
    seen = {start}
    frontier = [(start, 0)]
    while frontier:
        nxt = []
        for (cx, cy), first in frontier:
            for bit, dx, dy in steps:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in seen or not (0 <= nx < width and 0 <= ny < height):
                    continue
                if not first and bit in shut:
                    continue
                seen.add((nx, ny))
                tile = tiles[ny * width + nx]
                if (nx, ny) in cells:
                    if tile in walkable | HAZARD_FLOOR:
                        nxt.append(((nx, ny), first or bit))
                elif tile in walkable and tile not in HAZARD_FLOOR:
                    return first or bit
        frontier = nxt
    return 0


def onto_floor_patch(obs: dict, pad: int, travel: int = 4) -> bool:
    """`pad` carries feet that are off every boss_floor patch onto one within
    `travel` px. Route steps go round the patches (observation_grid), but aim
    taps, kiting and dodges press raw directions: 102 of 112 floor hits at the
    Blood Hydra were a step onto a patch that was already burning. On a patch,
    floor_patch_escape steers."""
    patches = obs.get("floor_patches")
    if not patches:
        return False

    def on(x: int, y: int) -> bool:          # boss_floor_tick's feet cell
        cx, cy = (x + 8) >> 3, (y + 12) >> 3
        return any(tx <= cx < tx + w and ty <= cy < ty + h
                   for tx, ty, w, h, _k in patches)

    x, y = obs["x"], obs["y"]
    dx, dy = pad_delta(pad)
    return not on(x, y) and any(on(x + dx * k, y + dy * k)
                                for k in range(1, travel + 1))


def onto_fading_plate(obs: dict, pad: int, reach: int = 4) -> bool:
    """#1227: True when `pad` would carry feet that are off every live
    warning plate onto one within `reach` px. Route steps already go round
    the plates (observation_grid), but aim taps and kiting press raw
    directions; beside a plate that see-sawed the feet on and off its edge
    until the drop (normal-vespine-s6-entry, the #1384 ROM). #1495: a moving
    hole in its warning counts too (warning_floor_cells)."""
    dx = (1 if pad & ACTION_RIGHT else 0) - (1 if pad & ACTION_LEFT else 0)
    dy = (1 if pad & ACTION_DOWN else 0) - (1 if pad & ACTION_UP else 0)
    if not dx and not dy:
        return False
    plates = set(warning_floor_cells(obs, *raw_grid(obs)))
    if not plates:
        return False
    fx, fy = obs["x"] + 8, obs["y"] + 12
    if (fx // 8, fy // 8) in plates:
        return False
    return any(((fx + dx * step) // 8, (fy + dy * step) // 8) in plates
               for step in range(1, reach + 1))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def axis_action(dx: int, dy: int, *, away: bool = False) -> int:
    if abs(dx) >= abs(dy):
        right = dx >= 0
        if away:
            right = not right
        return ACTION_RIGHT if right else ACTION_LEFT
    down = dy >= 0
    if away:
        down = not down
    return ACTION_DOWN if down else ACTION_UP


def corner_slide_open(obs: dict, dx: int, dy: int) -> bool:
    """Mirror room_movement.c room_player_corner_slide: 1-3 px either side."""
    sx, sy = (1 if dy else 0), (1 if dx else 0)
    open_sides = {-1, 1}
    for distance in (1, 2, 3):
        for sign in (-1, 1):
            if sign not in open_sides:
                continue
            x = obs["x"] + sign * sx * distance
            y = obs["y"] + sign * sy * distance
            if not pose_open(obs, x, y):
                open_sides.discard(sign)
            elif pose_open(obs, x + dx, y + dy):
                return True
    return False


def grid_step_action(obs: dict, start: tuple[int, int],
                     dx: int, dy: int) -> int:
    """Align the 12px feet box before following a tile-grid BFS edge.

    When the edge's first pixel step is already open from the real pose,
    take it: exact alignment is only needed to slip past a corner. Insisting
    on it made the pilot dither when its steps overshot the aligned pixel
    (2 px a decision, or a hero faster than 1 px a frame) and the start cell
    flipped each time (#720 follow-up).
    """
    if pose_open(obs, obs["x"] + dx, obs["y"] + dy):
        return axis_action(dx, dy)
    if corner_slide_open(obs, dx, dy):
        # The cartridge slides the hero up to 3 px around a corner while the
        # direction is held (room_player_corner_slide). Aligning by hand
        # instead overshot by a pixel each 2-frame decision and bounced
        # between two cells for good (stage 3 entry, Picsean).
        return axis_action(dx, dy)
    # Align on the START cell's pose: that is the pose the BFS edge was
    # validated from, and every pixel up to it stays inside the start cell.
    # Taking the nearer of start/start+1 could pick the next cell's pose,
    # which re-plans from that cell and steps straight back: a two-cell
    # dither that pinned 13 of 60 stage 1-3 runs.
    if dy:
        targets = (start[0] * 8 - 2, (start[0] + 1) * 8 - 2)
        target_x = next((x for x in targets if pose_open(obs, x, obs["y"])),
                        targets[0])
        if obs["x"] != target_x:
            return ACTION_RIGHT if obs["x"] < target_x else ACTION_LEFT
    if dx:
        targets = (start[1] * 8 - 8, (start[1] + 1) * 8 - 8)
        target_y = next((y for y in targets if pose_open(obs, obs["x"], y)),
                        targets[0])
        if obs["y"] != target_y:
            return ACTION_DOWN if obs["y"] < target_y else ACTION_UP
    return axis_action(dx, dy)


VIEW_W, VIEW_H = 160, 136   # ROOM_VIEW_W_PX / ROOM_VIEW_H_PX


def target_awake_from(obs: dict, enemy: dict, px: int, py: int) -> bool:
    """Would the camera at hero pose (px, py) keep ``enemy`` awake?

    In a room wider or taller than the view, entity_visibility.c clears
    EF_ON_SCREEN on bodies outside the camera (+-15 px), and combat.c only
    lets shots hit EF_ON_SCREEN bodies. Corvin fired 600+ frames through a
    sleeping Bomber 20 px above the view (stage 4 room 76, #893). The camera
    follows the hero at anchor (view - 16) / 2 (entity_world_draw.c
    world_camera_step); its 2 px easing and the 16 px refresh sector are
    covered by testing the bare view, not the 15 px slack.
    """
    world_w = obs.get("world_width") or VIEW_W
    world_h = obs.get("world_height") or VIEW_H
    if world_w <= VIEW_W and world_h <= VIEW_H:
        return True
    cam_x = max(0, min(world_w - VIEW_W, px - (VIEW_W - 16) // 2)) \
        if world_w > VIEW_W else 0
    cam_y = max(0, min(world_h - VIEW_H, py - (VIEW_H - 16) // 2)) \
        if world_h > VIEW_H else 0
    return (cam_x <= enemy["x"] < cam_x + VIEW_W
            and cam_y <= enemy["y"] < cam_y + VIEW_H)


def hostile_firing_action(obs: dict, enemy: dict, max_range: int,
                          *, player_x: int | None = None,
                          player_y: int | None = None) -> int:
    """Return the aim for a real, unobstructed eight-way weapon lane.

    Cardinal lanes need the target within 9 px of the axis; diagonal lanes
    need it within 9 px of the 45-degree line. Anything else is not a
    firing lane: combining A with a route step merely shoots along that step
    and inflates the trainer's attack count without hurting the target. ``player_x``/``player_y`` describe a candidate top-left pose for
    BFS; omitted values use the champion's current pose.
    """
    tiles, room_w, room_h = observation_grid(obs)
    px = obs["x"] if player_x is None else player_x
    py = obs["y"] if player_y is None else player_y
    if "on_screen" in enemy:
        # #893: a sleeping wide-room body takes no hits. From the current
        # pose trust the cart's flag; from a candidate pose, its camera.
        if player_x is None and player_y is None:
            if not enemy["on_screen"]:
                return 0
        elif not target_awake_from(obs, enemy, px, py):
            return 0
    # Player projectiles begin at +2 with a 7px box. Aim from their centre;
    # enemy entities use a 16px weak point even when a colossal BG projection
    # surrounds it.
    sx, sy = px + 6, py + 6
    ex, ey = enemy["x"] + 8, enemy["y"] + 8
    tol_x = tol_y = 9
    hitbox = enemy.get("hitbox", 0)
    if 0x11 <= hitbox <= 0xDD and hitbox & 0x0F:
        # #893: the cart hits on entity_t.hitbox (w, h from x, y;
        # combat.c SHOT_MISSES). Small bodies are 6x6 at their corner, so
        # the 16px model above passed shots 2px beside a Frost Lancer for
        # 2000 frames. A 7px shot overlaps when the centres are closer
        # than (7 + size) / 2; keep a pixel of margin.
        w, h = hitbox >> 4, hitbox & 0x0F
        ex, ey = enemy["x"] + w // 2, enemy["y"] + h // 2
        tol_x, tol_y = (7 + w) // 2 - 1, (7 + h) // 2 - 1
    dx, dy = ex - sx, ey - sy

    candidates = []
    if 0 < abs(dx) <= max_range and abs(dy) <= tol_y:
        candidates.append((abs(dy), ACTION_RIGHT if dx > 0 else ACTION_LEFT,
                           ex, sy))
    if 0 < abs(dy) <= max_range and abs(dx) <= tol_x:
        candidates.append((abs(dx), ACTION_DOWN if dy > 0 else ACTION_UP,
                           sx, ey))
    # Eight-way aim: d-pad diagonal + A fires on the diagonal, and the
    # default Hold Aim keeps that heading for the neutral-A beats that
    # follow (room_input_dir8). A diagonal shot covers its range along the
    # diagonal, so each axis only reaches about 0.7 of it.
    diagonal_reach = max_range * 7 // 10
    if (abs(dx) > tol_x and abs(dy) > tol_y
            and abs(abs(dx) - abs(dy)) <= min(tol_x, tol_y)
            and max(abs(dx), abs(dy)) <= diagonal_reach):
        side = abs(abs(dx) - abs(dy))
        action = ((ACTION_RIGHT if dx > 0 else ACTION_LEFT)
                  | (ACTION_DOWN if dy > 0 else ACTION_UP))
        candidates.append((side, action, ex, ey))
    if not candidates:
        return 0

    for _, action, tx, ty in sorted(candidates):
        # #977: walk the shot's own path, not a ray to the target. The cart
        # moves a shot along its d-pad heading (exactly 45 degrees on a
        # diagonal) and despawns it when its centre sample (x+4, y+4) lands
        # on a solid tile. A diagonal lane tolerates |dx| and |dy| up to 9 px
        # apart, so the straight ray to the target could pass beside a pillar
        # corner that the real 45-degree path clips (stage-9 room 192: 600
        # bubbles into one corner, the Fold Star never hit).
        step_x = (action & ACTION_RIGHT and 2) or (action & ACTION_LEFT and -2) or 0
        step_y = (action & ACTION_DOWN and 2) or (action & ACTION_UP and -2) or 0
        distance = max(abs(tx - sx) if step_x else 0, abs(ty - sy) if step_y else 0)
        clear = True
        for step in range(1, max(1, distance // 2)):
            ray_x, ray_y = sx + step_x * step, sy + step_y * step
            tile_x, tile_y = ray_x // 8, ray_y // 8
            if not (0 <= tile_x < room_w and 0 <= tile_y < room_h
                    and tiles[tile_y * room_w + tile_x] in SHOT_LANE_TILES
                    and shot_inside_border(ray_x, ray_y, room_w, room_h)):
                clear = False
                break
        if clear:
            return action
    return 0


def shot_inside_border(centre_x: int, centre_y: int,
                       room_w: int, room_h: int) -> bool:
    """#1146: projectile.c despawns player fire whose top-left (its centre
    sample less 4) is within 8 px of the room edge. A hero on the top row of
    Riftwild screen 3 held a DOWN lane to a Mire Spore for 600 frames: each
    shot was born at y 2 and died on its first move."""
    x, y = centre_x - 4, centre_y - 4
    return 8 <= x <= room_w * 8 - 8 and 8 <= y <= room_h * 8 - 8


def pose_open(obs: dict, px: int, py: int, overlays: bool = True) -> bool:
    """The cart's own step test (room_step.c room_player_step_allowed).

    Columns x + 2, x + 8 and x + 13; feet rows y + 8 and y + 15 must be
    walkable, body rows y and y + 7 free of full-body blockers. #1487: the
    pilot sampled only the two edge columns, so a one-tile pillar under the
    body's centre (x 99 over a column-13 pillar, Void room 213) read open:
    Sauran held Up into it for 1,200 frames beside a Fold Star, which hit
    it from 13 HP to 1. A pit stays closed at the edge columns only, as
    before: on the cart it is open air under the feet (a fall is the feet
    centre's business, pit_guard), so the centre column passes over one."""
    tiles, room_w, room_h = observation_grid(obs, overlays)
    feet = ((px + 2, py + 8), (px + 13, py + 8),
            (px + 2, py + 15), (px + 13, py + 15))
    if any(not (0 <= x < room_w * 8 and 0 <= y < room_h * 8)
           or tiles[(y // 8) * room_w + x // 8] not in _move["walkable"]
           for x, y in feet):
        return False
    if any(0 <= y < room_h * 8 and tiles[(y // 8) * room_w + (px + 8) // 8]
           not in _move["walkable"] and tiles[(y // 8) * room_w + (px + 8) // 8] != BGT_PIT
           for y in (py + 8, py + 15)):
        return False
    body = ((px + 2, py), (px + 8, py), (px + 13, py),
            (px + 2, py + 7), (px + 8, py + 7), (px + 13, py + 7))
    return all(not (0 <= x < room_w * 8 and 0 <= y < room_h * 8)
               or tiles[(y // 8) * room_w + x // 8]
               not in FULL_BODY_BLOCKERS for x, y in body)


def giant_orbit_action(obs: dict, enemy: dict, aim: int) -> int:
    """Sidestep a colossal body instead of backing into an arena wall."""
    px, py = obs["x"], obs["y"]
    if aim in (ACTION_LEFT, ACTION_RIGHT):
        choices = ((ACTION_UP, 0, -1), (ACTION_DOWN, 0, 1)) \
            if py > 60 else ((ACTION_DOWN, 0, 1), (ACTION_UP, 0, -1))
    else:
        choices = ((ACTION_LEFT, -1, 0), (ACTION_RIGHT, 1, 0)) \
            if px > 72 else ((ACTION_RIGHT, 1, 0), (ACTION_LEFT, -1, 0))
    retreat = {
        ACTION_UP: (ACTION_DOWN, 0, 1),
        ACTION_DOWN: (ACTION_UP, 0, -1),
        ACTION_LEFT: (ACTION_RIGHT, 1, 0),
        ACTION_RIGHT: (ACTION_LEFT, -1, 0),
    }[aim]
    kept = orbit_kept(obs, choices)
    if kept:
        return kept
    for action, step_x, step_y in (*choices, retreat):
        if pose_open(obs, px + step_x, py + step_y):
            orbit_remember(obs, action)
            return action
    return retreat[0]


# #1146: the sidestep side above flips at the room's midline (py 60, px 72),
# so a hero on it stepped across and straight back: Corvin held y 60-61 for
# 1,000+ frames beside a giant in stage-4 room 86. An orbit keeps its side
# while that side is open and the orbit is still running (a beat within
# ORBIT_COMMIT_GAP loop passes, same room); a blocked side, a new room or a
# lapse re-chooses as before.
ORBIT_COMMIT_GAP = 8
_orbit: dict = {}


def _orbit_key(obs: dict) -> tuple:
    return (obs.get("room"), obs.get("world_screen"), obs.get("world_mode"))


def orbit_kept(obs: dict, choices) -> int:
    """The running orbit's side when it is still one of ``choices`` and open."""
    counter = obs.get("loop_counter")
    if (counter is None or _orbit.get("key") != _orbit_key(obs)
            or ((counter - _orbit["counter"]) & 0xFFFF) > ORBIT_COMMIT_GAP):
        return 0
    for action, step_x, step_y in choices:
        if (action == _orbit["pad"]
                and pose_open(obs, obs["x"] + step_x, obs["y"] + step_y)):
            _orbit["counter"] = counter
            return action
    return 0


def orbit_remember(obs: dict, action: int) -> None:
    counter = obs.get("loop_counter")
    if counter is not None:
        _orbit.update(key=_orbit_key(obs), counter=counter, pad=action)


# #1661: a cornered retreat looks this many pixels (4-way steps) round the
# hero for a pose with a firing lane before giving up to a wall press.
CORNER_LANE_REACH = 8
# #1661: once cornered, keep fighting that target from its corner for this
# many frames: a step off the wall makes the plain retreat open again (back
# into the pocket), and it undid the step on the next beat.
CORNER_COMMIT = 90
_corner = {"key": None, "until": 0}


def cart_safe_pose(obs: dict, px: int, py: int) -> bool:
    """#1661: the cart's own rule for standing at (px, py), not the pilot's.

    pose_open with move_walkable drops HAZARD_FLOOR (spikes) at every foot
    probe. The cart walks spikes (room_step) and its spike damage reads only
    the feet centre, (x + 8, y + 12) (room.c feet_tile), so a pose with one
    probe on a spike tile and the centre off it is free on the cart."""
    saved = _move["walkable"]
    _move["walkable"] = saved | HAZARD_FLOOR
    try:
        if not pose_open(obs, px, py):
            return False
    finally:
        _move["walkable"] = saved
    return not feet_on_hazard(obs, px, py)


def feet_on_hazard(obs: dict, px: int, py: int) -> bool:
    """The feet centre at pose (px, py) is on spikes or a pit (room.c's
    feet_tile: spike damage, a fall)."""
    tiles, room_w, room_h = observation_grid(obs)
    fx, fy = (px + 8) // 8, (py + 12) // 8
    return (0 <= fx < room_w and 0 <= fy < room_h
            and tiles[fy * room_w + fx] in HAZARD_FLOOR | {BGT_PIT})


def lands_on_hazard(obs: dict, px: int, py: int) -> bool:
    """#1661: a tap to (px, py) would put the feet centre on a hazard. A tap
    the cart blocks (a wall) only turns the hero (room.c sets facing either
    way), so it is not one."""
    saved = _move["walkable"]
    _move["walkable"] = saved | HAZARD_FLOOR
    try:
        if not pose_open(obs, px, py):
            return False
    finally:
        _move["walkable"] = saved
    return feet_on_hazard(obs, px, py)


def cornered_lane_action(obs: dict, enemy: dict, max_range: int) -> int:
    """#1661: fight from a corner the room retreat cannot leave.

    Sauran sat 1,400 frames in a one-tile pocket on Ember room 49's north
    wall beside a Fold Star, pressing the lava to its left: left, up and
    every pose below read closed (a foot probe on spikes), and from y 0 no
    shot lives (projectile.c despawns fire born inside the 8 px border,
    #1146). Fire the lane from here if there is one: turn with a tap, then
    A alone (an aim tap also walks a pixel, toward the body). Otherwise step
    toward the nearest cart-safe pose, within CORNER_LANE_REACH and touching
    no hazard, that has one. Returns 0 when there is none."""
    px, py = obs["x"], obs["y"]

    def lane_from(x: int, y: int) -> int:
        """A lane from (x, y) whose turn tap (it walks a pixel) is safe."""
        lane = hostile_firing_action(obs, enemy, max_range,
                                     player_x=x, player_y=y)
        tx, ty = pad_delta(lane)
        return lane if lane and not lands_on_hazard(obs, x + tx, y + ty) \
            else 0

    lane = hostile_firing_action(obs, enemy, max_range)
    if lane and KILN_FACE.get(lane) == obs.get("facing"):
        return ACTION_A
    lane = lane_from(px, py) if lane else 0
    if lane:
        return lane | ACTION_A
    steps = ((ACTION_DOWN, 0, 1), (ACTION_UP, 0, -1),
             (ACTION_RIGHT, 1, 0), (ACTION_LEFT, -1, 0))
    seen = {(px, py)}
    queue = deque([(px, py, 0)])
    while queue:
        x, y, first = queue.popleft()
        for action, sx, sy in steps:
            nx, ny = x + sx, y + sy
            if ((nx, ny) in seen
                    or abs(nx - px) + abs(ny - py) > CORNER_LANE_REACH):
                continue
            seen.add((nx, ny))
            if (not cart_safe_pose(obs, nx, ny) or hazard_score(obs, nx, ny)
                    or any(detour_too_close({**obs, "x": nx, "y": ny}, h, 0)
                           for h in obs["hostiles"])):
                continue
            step = first or action
            if lane_from(nx, ny):
                return step
            queue.append((nx, ny, step))
    return 0


def corner_holding(obs: dict, elapsed: int) -> bool:
    """#1661: a cornered fight is live in this room and the hero stands on a
    cart-safe pose of it. unstick_step (#1178) would walk it back to a pose
    the pilot calls legal: the pocket, where no shot lives."""
    key = _corner["key"]
    return (key is not None
            and key[:2] == (obs.get("room"), obs.get("world_screen"))
            and 0 <= _corner["until"] - elapsed <= CORNER_COMMIT
            and cart_safe_pose(obs, obs["x"], obs["y"]))


def ordinary_retreat_action(obs: dict, enemy: dict) -> int:
    """Back away from a body threat without repeatedly walking into a wall.

    The ordinary-room audit used to return the direct away direction even when
    the champion's feet were already flush with scenery.  Fast contact enemies
    could then drain an entire heart bar while the policy held a visibly dead
    input.  Try that honest retreat first, then strafe toward the room's open
    half.  This observes only the same current tile/body positions a player can
    see and does not predict procgen or future AI state.
    """
    px, py = obs["x"], obs["y"]
    dx, dy = enemy["x"] - px, enemy["y"] - py
    away = axis_action(dx, dy, away=True)
    if abs(dx) >= abs(dy):
        sidesteps = (ACTION_DOWN, ACTION_UP) if py < 60 \
            else (ACTION_UP, ACTION_DOWN)
    else:
        sidesteps = (ACTION_RIGHT, ACTION_LEFT) if px < 72 \
            else (ACTION_LEFT, ACTION_RIGHT)
    deltas = {
        ACTION_UP: (0, -1), ACTION_RIGHT: (1, 0),
        ACTION_DOWN: (0, 1), ACTION_LEFT: (-1, 0),
    }
    for action in (away, *sidesteps):
        step_x, step_y = deltas[action]
        if pose_open(obs, px + step_x, py + step_y):
            return action
    return away


BGT_DOOR = 3
DOOR_EXIT_MARGIN = 12
LIP_SLIDE = 6   # px a step along a door's edge may carry the hero (#1388)
DASH_EXIT_MARGIN = 28       # a dodge-dash lunges ~20 px, plus input lag (#883)


def steps_out_door(obs: dict, pad: int,
                   margin: int = DOOR_EXIT_MARGIN) -> bool:
    """True when this pad step heads out through a door the hero is near.

    Mirrors room.c's door detection: the room is left once x <= 0,
    x >= width - 16, y <= 0 or y >= height - 16 with BGT_DOOR on that edge
    at the body's x + 8 / y + 12. Input lag and momentum carry a 2-frame
    tap 5+ px (stage 3 court: a tap at x 224 exited at 232), so any step
    toward the edge within DOOR_EXIT_MARGIN px of the threshold counts.
    """
    dx, dy = pad_delta(pad)
    if not (dx or dy):
        return False
    tiles, room_w, room_h = observation_grid(obs)
    px, py = obs["x"], obs["y"]

    # #883: a Riftwild field is left over a boundary path tile, not a gold
    # door. Without this a retreat from a field enemy beside the arrival edge
    # backed the hero onto the previous screen, and the next screen's arrival
    # did the same: a two-field shuttle (21/27, 8/14, 2/3).
    exits = (BGT_DOOR, BGT_PATH) if obs.get("world_mode") else (BGT_DOOR,)

    def door(tx: int, ty: int) -> bool:
        return (0 <= tx < room_w and 0 <= ty < room_h
                and tiles[ty * room_w + tx] in exits)

    row, col = (py + 12) // 8, (px + 8) // 8
    if ((dx < 0 and px <= margin and door(0, row))
            or (dx > 0 and px >= room_w * 8 - 16 - margin
                and door(room_w - 1, row))
            or (dy < 0 and py <= margin and door(col, 0))
            or (dy > 0 and py >= room_h * 8 - 16 - margin
                and door(col, room_h - 1))):
        return True
    # #1388: a hero already on an edge's threshold leaves as soon as the
    # body's column (row) reaches a door there, so a step ALONG the edge
    # exits too: a fight in stage-1 rune room 12 backed onto the north edge
    # beside the door and slid into it (12 -> 11 at phases 1-5). Look
    # LIP_SLIDE px along the step, as input lag carries a tap.
    nx, ny = px + dx * LIP_SLIDE, py + dy * LIP_SLIDE
    ncol, nrow = (nx + 8) // 8, (ny + 12) // 8
    return bool((dx and ((py <= 0 and door(ncol, 0))
                         or (py >= room_h * 8 - 16
                             and door(ncol, room_h - 1))))
                or (dy and ((px <= 0 and door(0, nrow))
                            or (px >= room_w * 8 - 16
                                and door(room_w - 1, nrow)))))


def door_lip_sidestep(obs: dict, pad: int) -> int:
    """An in-room move for a hero whose step `pad` would leave by a door.

    Prefer sliding along the wall (perpendicular to the blocked step) on the
    side away from the nearest hostile, then the other side, then stepping
    back into the room. Each candidate must be open two pixels out and must
    not itself head out of a door. Returns 0 when nothing qualifies.
    """
    dx, dy = pad_delta(pad)
    if not (dx or dy):
        return 0
    px, py = obs["x"], obs["y"]
    near = min(obs["hostiles"], default=None,
               key=lambda h: abs(h["x"] - px) + abs(h["y"] - py))
    if dy:
        away = ACTION_LEFT if near is None or near["x"] >= px else ACTION_RIGHT
        sides = (away, ACTION_RIGHT if away == ACTION_LEFT else ACTION_LEFT)
        inward = ACTION_DOWN if dy < 0 else ACTION_UP
    else:
        away = ACTION_UP if near is None or near["y"] >= py else ACTION_DOWN
        sides = (away, ACTION_DOWN if away == ACTION_UP else ACTION_UP)
        inward = ACTION_RIGHT if dx < 0 else ACTION_LEFT
    for cand in (*sides, inward):
        cx, cy = pad_delta(cand)
        if (pose_open(obs, px + 2 * cx, py + 2 * cy)
                and not steps_out_door(obs, cand)):
            return cand
    return 0


def cell_open(tiles: list[int], room_w: int, room_h: int,
              x: int, y: int) -> bool:
    """pose_open for the grid-aligned pose of tile cell (x, y).

    grid_step_action aligns the hero to px = 8x - 2, py = 8y - 8. There the
    12px feet box covers columns x..x+1 of row y only, and the body box
    covers the same columns of row y - 1, which must be clear of full-body
    blockers (pillar tops, crates). A step between two open aligned poses
    only crosses rows that one of them covers, so every route step is a
    move the cartridge accepts.

    Two older approximations caused #720. The body row was checked only on
    vertical steps, so a route slid sideways under a pillar strip and the
    pilot held one direction into it forever. And the feet had to clear a
    second row (y + 1), so a two-row gap between pillars read as a wall
    and cut real rooms in half.
    """
    if not (0 <= x < room_w - 1 and 0 <= y < room_h - 1):
        return False
    walkable = _move["walkable"]
    if tiles[y * room_w + x] not in walkable \
            or tiles[y * room_w + x + 1] not in walkable:
        return False
    return y == 0 or all(tiles[(y - 1) * room_w + xx] not in FULL_BODY_BLOCKERS
                         for xx in (x, x + 1))


def _bfs(tiles: list[int], room_w: int, room_h: int,
         start: tuple[int, int], goals: set, allow=None) -> tuple:
    """Breadth-first search over open cells. Returns (goal reached or None,
    parent map). ``allow``, when given, also gates every cell past start."""
    queue = [start]
    parent = {start: None}
    for current in queue:
        if current in goals:
            return current, parent
        x, y = current
        for nxt in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            if (nxt not in parent and cell_open(tiles, room_w, room_h, *nxt)
                    and (allow is None or allow(nxt))):
                parent[nxt] = current
                queue.append(nxt)
    return None, parent


# #720: doors the pilot pushed against from their goal cell without moving
# (closed in-game: a sealed sanctuary door, a keyed door). Keyed by room so a
# new room starts clean; reset_pilot forgets them with each new state.
_blocked_doors: set = set()
_door_push = {"key": None, "since": 0}
DOOR_PUSH_FRAMES = 120


# #975: the pilot can sit in one spot for 1,000+ frames with live hostiles
# and no kill. route_to_hostile reverses every beat (the nearest of two
# sleepers swaps with each 1 px step; a target bobbing 1 px across a lane
# boundary moves the best firing pose from side to side), or it pushes into
# a wall it cannot pass (stage-4 room 70: UP at (92,40) for the whole run,
# a Mirror Moth below). If the pose stays inside a DITHER_BOX px box (a
# shuttle in a lane spans up to ~28 px: stage-4 room 66, y 84-112) for
# DITHER_FRAMES frames with no kill, the pilot commits for DITHER_COMMIT
# frames to a direction that really moves: a perpendicular first (toward the
# nearest hostile), then the opposite. Attack bits pass through. A kill, a
# new room, an empty room or a Colossus restarts the watch.
#
# #1027: that nudge alone was not enough. Corvin shuttled 1-3 px across its
# retreat radius for 2,000+ frames in stage-5 room 87 (seed 0x5EED1234): its
# only firing poses lay in a pocket behind a crystal column, inside the
# radius, so the route turned back at the radius line every beat; each
# 40-frame nudge resumed the same shuttle. Two changes:
# - Net displacement: besides the box, a pose that ends within JITTER_NET px
#   of where it stood DITHER_FRAMES frames earlier (no kill, same room) trips
#   the breaker, however wide the jitter in between.
# - Detour first: the commit now walks the BFS route to a real firing pose on
#   the nearest hostile, ignoring the retreat radius, and fires from the lane
#   once it has one (DETOUR_FRAMES). The perpendicular nudge is the fallback
#   when no firing pose is reachable.
DITHER_BOX = 24
DITHER_FRAMES = 300
DITHER_COMMIT = 40
DITHER_MIN_TRAVEL = 8
JITTER_NET = 4
DETOUR_FRAMES = 240
# #1495: px kept between a detour target's hitbox and the hero's hurtbox
# before the detour may hold a firing pose (see detour_too_close).
DETOUR_CONTACT_MARGIN = 6
# #1610: beats a detour may hand back to the routed beat (its target inside
# DETOUR_CONTACT_MARGIN) before it counts as failed. Lane 6 traced a 1-HP
# Wolfkin in Void room 191: every Claw lane pose on a 15x15 Nox Basilisk is
# inside the margin, so each 240-frame detour returned the retreat, the very
# beat that made the shuttle, on every frame, and the stall ran ~5,000
# frames. Past the limit the breaker commits to an escape step instead.
DETOUR_DEFER_LIMIT = 30
_dither = {"box": None, "since": 0, "count": 0, "room": None, "hp0": {},
           "commit": 0, "pad": 0, "last_pad": 0,
           "trail": [], "detour": None, "deferred": 0}


# #1052: a target the breaker keeps tripping on is passed over. In a sealed
# wide court the nearest body can be one no pose reaches or hits: a Blue
# Crawler in a hedge ring held Easy Wolfkin by the east door for 5,000+
# frames (stage-4 room 94, seed FACEB00C); each detour walked to the ring and
# gave up, and the next beat picked the same body while two survivors off
# screen kept the room sealed. A detour that finds no route, or a second trip
# on a target whose HP has not fallen, shuns it for SHUN_FRAMES; the pilot,
# its detour and its escape step then take the nearest other live hostile,
# on screen or not. With every hostile shunned they take the nearest again.
SHUN_FRAMES = 900
_shunned: dict = {}
_trips: dict = {}


def _target_key(obs: dict, enemy: dict) -> tuple:
    return (obs.get("room"), obs.get("world_screen"), enemy.get("slot"))


def _shun(obs: dict, enemy: dict, elapsed: int) -> None:
    _shunned[_target_key(obs, enemy)] = elapsed + SHUN_FRAMES
    _trips.pop(_target_key(obs, enemy), None)


# #1063: a Fold Star (content/src/enemies.rs FOLDING_STAR) takes hits only
# while contracted (state 0, closed_ticks 60) and rejects every shot while
# bloomed (state 1, open_ticks 83, longer with a fractal bloom); phase_timer
# is its countdown to the next flip (ai_data[1], fold_star_update). Courts of
# 14 stars at 20 HP desync their phases, yet the nearest body was the target:
# on the stage-2 Ember court (room 49, seed DEC13001) Sauran's target was
# bloomed on 643 of 1,300 frames while another star lay open on 1,238, and
# the room took 4,500 frames. A Fold Star's cost is now its distance plus
# the frames its window keeps the hero waiting after the walk to firing
# range: nothing while it stays open long enough, else the wait for the
# next contraction. A held target keeps the pick unless
# another is TARGET_STICK cheaper, so open windows on two stars do not flip
# the route every frame. Every other body keeps the plain nearest pick.
ENEMY_FOLD_STAR = 11
FOLD_OPEN_TICKS = 83
FOLD_WALK_MARGIN = 8        # frames left in a window still worth walking to
# Frames left for a strike from inside the retreat radius: the bloom bursts
# from the core when the window closes, and a hero still beside it took it
# (Normal Wolfkin died in the stage-3 courts striking to the last 8 frames).
FOLD_STRIKE_MARGIN = 20
TARGET_STICK = 24
_held_target: dict = {"key": None}


def fire_reach(obs: dict, enemy: dict) -> int:
    """The firing range _controller_action holds for this kit and body."""
    class_id = obs.get("class_id", 0) % len(FIRE_RANGES)
    if not enemy.get("giant"):
        if class_id == 1:
            return SAURAN_ROOM_FIRE
        if class_id == 4:
            return VESPINE_ROOM_FIRE
    return FIRE_RANGES[class_id]


def fold_open(enemy: dict) -> bool:
    """A contracted Fold Star (the only phase that takes hits) with
    FOLD_STRIKE_MARGIN frames of its window left."""
    return (enemy.get("kind") == ENEMY_FOLD_STAR and enemy.get("state", 1) == 0
            and enemy.get("phase_timer", 0) >= FOLD_STRIKE_MARGIN)


def target_cost(obs: dict, enemy: dict) -> int:
    """Manhattan distance, plus for a Fold Star the frames its damage window
    keeps the hero waiting once the walk to firing range is done."""
    dist = abs(enemy["x"] - obs["x"]) + abs(enemy["y"] - obs["y"])
    if enemy.get("kind") != ENEMY_FOLD_STAR or "phase_timer" not in enemy:
        return dist
    walk = max(0, dist - fire_reach(obs, enemy))
    timer = enemy.get("phase_timer", 0)
    if enemy.get("state", 0) == 0:
        if walk + FOLD_WALK_MARGIN <= timer:
            return dist
        return dist + max(0, timer + FOLD_OPEN_TICKS - walk)
    return dist + max(0, timer - walk)


BRIAR_ADD_NEAR = 24


def pick_target(obs: dict, elapsed: int = 0) -> dict:
    """The cheapest hostile the breaker has not shunned (#1052): the nearest,
    with Fold Stars costed by their damage window (#1063)."""
    welcome = [h for h in obs["hostiles"]
               if _shunned.get(_target_key(obs, h), -1) <= elapsed]
    pool = welcome or obs["hostiles"]
    # #1300 step 4: Hexa's closed heart is no target while a brood lives,
    # even one the breaker shunned: the whole sanctum is floor, and the idle
    # core would only walk the pilot between summoning points (a 10-minute
    # stall with the last brood asleep off view, bot Wolfkin seed 1).
    pool = ([h for h in pool if not h.get("hexa_idle")]
            or [h for h in obs["hostiles"] if not h.get("hexa_idle")] or pool)
    if dusk_linked(obs):
        # #1582: shots on the linked reaper come back; its wisps are the
        # target while the link holds.
        pool = [h for h in pool if not h.get("giant")] or pool
    # #1726: Briar Crown's opening is worth more than its young. With a ripe
    # bud up or the mouth open, only an add close enough to bite is a target;
    # the nearest-body rule spent every opening on the snakelets.
    core = next((h for h in pool if h.get("briar_target") or h.get("briar_open")), None)
    if core is not None:
        pool = [h for h in pool if h is core
                or abs(h["x"] - obs["x"]) + abs(h["y"] - obs["y"]) <= BRIAR_ADD_NEAR]
    best = min(pool, key=lambda h: (h is core, target_cost(obs, h)))
    held = next((h for h in pool
                 if _target_key(obs, h) == _held_target["key"]), None)
    if (held is not None and held is not best
            and held.get("kind") == ENEMY_FOLD_STAR
            and target_cost(obs, held) <= target_cost(obs, best) + TARGET_STICK):
        best = held
    _held_target["key"] = _target_key(obs, best)
    return best


def _dither_nearest(obs: dict, elapsed: int = 0) -> dict:
    return pick_target(obs, elapsed)


# #1596: a body that holds still and is hittable only from inside the
# retreat radius. Wolfkin's Claw lanes on a Nox Basilisk wedged in Void room
# 191's corner all lay 8-16 px from it (Wolfkin retreats at 24), so the route
# stepped in, the retreat stepped out, and the hero shuttled 8 px for 5,000
# frames at 1 HP (the beam leaves the last half-heart, enemy_new_ai.c) with
# no hit either way. The dither breaker tripped every ~540 frames, but its
# detour handed the retreat back (#1495's contact margin covers every one of
# those lanes) and shunning the room's only body re-picked it. Backing off
# can never hit a body that does not move and has no lane outside the
# radius, and the sealed room never opens: engage instead, from a lane pose
# STILL_CONTACT_MARGIN px off the body's hitbox, never stepping into contact
# (scripts/test_pilot_still_body.py).
STILL_FRAMES = 90           # unmoved (within STILL_DRIFT px) this long
STILL_DRIFT = 1
STILL_CONTACT_MARGIN = 1    # px a firing pose keeps off its hitbox
_still: dict = {}
_outside_seen: dict = {}  # (target, pose, reach, radius) -> a lane outside


def target_still(obs: dict, enemy: dict, elapsed: int) -> bool:
    """True once ``enemy`` has stayed within STILL_DRIFT px of one spot for
    STILL_FRAMES frames (observed positions only; no AI state)."""
    key = _target_key(obs, enemy)
    x, y = enemy["x"], enemy["y"]
    seen = _still.get(key)
    if (seen is None or abs(seen[0] - x) > STILL_DRIFT
            or abs(seen[1] - y) > STILL_DRIFT or elapsed < seen[2]):
        _still[key] = (x, y, elapsed)
        return False
    return elapsed - seen[2] >= STILL_FRAMES


def _centre_away(obs: dict, enemy: dict) -> int:
    """A pad that walks the hero's hurtbox centre away from the body's hitbox
    centre (open poses only; 0 when boxed in). ordinary_retreat_action works
    from the body's top-left, which points the wrong way once the hero's feet
    are inside a 15 px box (#1596: it stepped DOWN into a Nox Basilisk)."""
    hb = enemy.get("hitbox", 0x66) or 0x66
    dx = enemy["x"] + (hb >> 4) // 2 - (obs["x"] + 8)
    dy = enemy["y"] + (hb & 0x0F) // 2 - (obs["y"] + 12)
    away = axis_action(dx, dy, away=True)
    side = ((ACTION_LEFT, ACTION_RIGHT) if away & (ACTION_UP | ACTION_DOWN)
            else (ACTION_UP, ACTION_DOWN))
    for pad in (away, *side):
        sx, sy = pad_delta(pad)
        if (pose_open(obs, obs["x"] + sx, obs["y"] + sy)
                and not detour_too_close({**obs, "x": obs["x"] + sx,
                                          "y": obs["y"] + sy}, enemy, -1)):
            return pad
    for pad in (away, *side):
        sx, sy = pad_delta(pad)
        if pose_open(obs, obs["x"] + sx, obs["y"] + sy):
            return pad
    return 0


def _clear_step(obs: dict, enemy: dict, pad: int, margin: int = 0) -> bool:
    """True when a press of ``pad`` keeps the hero ``margin`` px off contact.
    One press can move 2 px: room.c carries player.move_acc across frames
    (5 per px), so Wolfkin (SPD 6) gains a second pixel one press in five."""
    sx, sy = pad_delta(pad & 0x0F)
    return not detour_too_close({**obs, "x": obs["x"] + 2 * sx,
                                 "y": obs["y"] + 2 * sy}, enemy, margin)


def _lane_outside(obs: dict, enemy: dict, reach: int, retreat: int) -> bool:
    """route_to_hostile's verdict on a lane outside the radius, kept per body
    pose: the goal scan is ~8 ms, and a still body asks it every beat."""
    key = (_target_key(obs, enemy), enemy["x"], enemy["y"], reach, retreat)
    if key not in _outside_seen:
        _route_outside["found"] = False
        route_to_hostile(obs, enemy, reach, retreat)
        _outside_seen[key] = _route_outside["found"]
    return _outside_seen[key]


def engage_still(obs: dict, enemy: dict, reach: int, retreat: int,
                 elapsed: int, still: bool) -> int | None:
    """One beat against a still body with no lane outside the retreat radius
    (#1596): strike from a lane, or step toward one, never onto the body.
    None keeps the ordinary beat (the target moves, or a lane outside the
    radius exists)."""
    if enemy.get("kind") == ENEMY_FOLD_STAR or not still:
        return None
    if detour_too_close(obs, enemy, 0):
        # Touching it (a dodge or a knock can land the hero inside the box):
        # get out by the centres first.
        return _centre_away(obs, enemy) or None
    if _lane_outside(obs, enemy, reach, retreat):
        return None
    lane = hostile_firing_action(obs, enemy, reach)
    if lane:
        # A d-pad press both aims and walks, and from these poses a press or
        # two closer is contact. Press the lane only while that stays clear.
        clear = _clear_step(obs, enemy, lane)
        if obs.get("class_id") == 0:
            # Wolfkin: a pad + A is the stab (+6); neutral A is the spin (+2),
            # which needs no aim (wolfkin_sword.c), so it never walks in.
            return (lane | ACTION_A) if clear and elapsed % 8 < 2 else ACTION_A
        if _taps.get("aim") == lane:
            return ACTION_A          # every pad press re-aims (room.c)
        if clear:
            return lane | ACTION_A
        return _centre_away(obs, enemy) or ACTION_A
    # A goal pose keeps STILL_CONTACT_MARGIN px off the body; the walk there
    # never touches it.
    step = route_to_hostile(
        obs, enemy, reach, lane_ok=lambda x, y: not detour_too_close(
            {**obs, "x": x, "y": y}, enemy, STILL_CONTACT_MARGIN)) & 0x0F
    if not step or not _clear_step(obs, enemy, step):
        return None
    return step


def detour_too_close(obs: dict, enemy: dict,
                     margin: int = DETOUR_CONTACT_MARGIN) -> bool:
    """True when ``enemy``'s hitbox (entity_t.hitbox nibbles from its x, y)
    comes within ``margin`` px of the hero's hurtbox, x+5..x+10 and y+9..y+14
    inclusive (entity.c aabb_overlap_player); margin 0 is the cart's contact."""
    px, py = obs["x"], obs["y"]
    hb = enemy.get("hitbox", 0x66) or 0x66
    ex, ey, ew, eh = enemy["x"], enemy["y"], hb >> 4, hb & 0x0F
    return (px + 11 + margin > ex and px + 5 - margin < ex + ew
            and py + 15 + margin > ey and py + 9 - margin < ey + eh)


def _dither_detour(obs: dict, action: int, elapsed: int) -> int | None:
    """One beat of a detour: fire from a lane on the detour target, or step
    along the BFS route to one. None when the target is gone or unreachable.

    #1495: a target whose body is on the hero gets the routed beat (the
    retreat) instead. The detour used to hold its lane at any range, so
    against the Dread Reaper, a 160-HP hunt that walks at the hero and hits
    for 2 on contact, the pilot stood still firing point-blank while the
    Reaper walked onto it every time its invulnerability ran out: 15 soak
    deaths, Picsean 3/3 in stage-3 room 56 on main b30c7bfb5."""
    slot = _dither["detour"]
    enemy = next((h for h in obs["hostiles"] if h.get("slot", -1) == slot), None)
    if enemy is None:
        return None
    if detour_too_close(obs, enemy):
        _dither["deferred"] += 1
        return action
    reach = FIRE_RANGES[obs.get("class_id", 0) % len(FIRE_RANGES)]
    lane = hostile_firing_action(obs, enemy, reach)
    if lane:
        return (lane | ACTION_A) if elapsed % 8 < 2 else ACTION_A
    step = route_to_hostile(obs, enemy, reach) & 0x0F
    if not step:
        _shun(obs, enemy, elapsed)          # #1052: no route reaches it
        return None
    return (action & ~0x0F & ~ACTION_A) | step


def _dither_escape(obs: dict, last_pad: int, elapsed: int = 0,
                   away: dict | None = None) -> int:
    """A cardinal pad that moves the hero DITHER_MIN_TRAVEL px or more.

    #1610: with ``away`` (a body the hero is on) see _escape_off instead."""
    if away is not None:
        return _escape_off(obs, away)
    px, py = obs["x"], obs["y"]
    near = pick_target(obs, elapsed)
    if last_pad & (ACTION_UP | ACTION_DOWN):
        toward = ACTION_RIGHT if near["x"] >= px else ACTION_LEFT
        side = ACTION_LEFT if toward == ACTION_RIGHT else ACTION_RIGHT
        back = ACTION_DOWN if last_pad & ACTION_UP else ACTION_UP
        order = (toward, side, back)
    else:
        toward = ACTION_DOWN if near["y"] >= py else ACTION_UP
        side = ACTION_UP if toward == ACTION_DOWN else ACTION_DOWN
        back = (ACTION_LEFT if last_pad & ACTION_RIGHT else ACTION_RIGHT) \
            if last_pad else toward
        order = (toward, side, back)
    for pad in order:
        ex, ey = _path(obs, pad)[-1]
        if abs(ex - px) + abs(ey - py) >= DITHER_MIN_TRAVEL:
            return pad
    return 0


def _escape_off(obs: dict, body: dict) -> int:
    """#1610: the cardinal pad that takes the hero off ``body``: it moves
    DITHER_MIN_TRAVEL px or more, ends farther from the body's centre and
    out of contact, and touches the body (hurtbox on hitbox, no margin) on
    the fewest poses of its path, then ends farthest off. Judging by the
    end alone let a pad cross a 15x15 body to its far side (the review's
    case: 15 of 24 poses in contact). 0 when no pad qualifies."""
    px, py = obs["x"], obs["y"]

    def gap(x: int, y: int) -> int:
        return abs(x + 8 - body["x"] - 8) + abs(y + 12 - body["y"] - 8)

    def touch(x: int, y: int) -> bool:
        return detour_too_close({"x": x, "y": y}, body, 0)
    best, best_key = 0, None
    for pad in (ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT):
        path = _path(obs, pad)
        ex, ey = path[-1]
        if (abs(ex - px) + abs(ey - py) < DITHER_MIN_TRAVEL
                or gap(ex, ey) <= gap(px, py) or touch(ex, ey)):
            continue
        key = (sum(touch(x, y) for x, y in path), -gap(ex, ey))
        if best_key is None or key < best_key:
            best, best_key = pad, key
    return best


def _dither_escalate(obs: dict, action: int, elapsed: int, away: dict) -> int | None:
    """#1610: drop the detour and commit to an escape step off ``away``.
    None when no such step moves the hero; the detour stays dropped, and a
    trip falls back to the plain escape step (walls on every side)."""
    _dither.update(detour=None, deferred=0)
    escape = _dither_escape(obs, _dither["last_pad"], elapsed, away)
    if not escape:
        return None
    _dither.update(commit=DITHER_COMMIT - 1, pad=escape)
    return (action & ~0x0F) | escape


def break_dither(obs: dict, action: int, elapsed: int) -> int:
    """Pass ``action`` through, or hold an escape step while a stall in one
    spot is being broken (see DITHER_FRAMES)."""
    hostiles = obs["hostiles"]
    pad = action & 0x0F
    if pad:
        _dither["last_pad"] = pad
    if _dither["commit"]:
        _dither["commit"] -= 1
        if hostiles and _dither["detour"] is not None:
            slot = _dither["detour"]
            beat = _dither_detour(obs, action, elapsed)
            if beat is not None and _dither["deferred"] >= DETOUR_DEFER_LIMIT:
                # #1610: the detour has only handed back the routed beat.
                body = next(h for h in hostiles if h.get("slot", -1) == slot)
                escape = _dither_escalate(obs, action, elapsed, body)
                if escape is not None:
                    return escape
                _dither["commit"] = 0
                return action
            if beat is not None:
                return beat
            _dither.update(commit=0, detour=None)
        elif hostiles:
            return (action & ~0x0F) | _dither["pad"]
        _dither.update(commit=0, detour=None)
    x, y = obs["x"], obs["y"]
    # Live bodies by slot (#1186): stacked Fold Stars share a pixel from
    # frame to frame, so a count of distinct poses fell 4 -> 3 with no kill
    # and restarted the watch every few frames.
    count = len({h.get("slot", (h["x"], h["y"])) for h in hostiles})
    box = _dither["box"]
    trail = _dither["trail"]
    if (not hostiles or any(h.get("giant") for h in hostiles)
            or obs.get("room") != _dither["room"] or count < _dither["count"]):
        trail.clear()
    trail.append((elapsed, x, y))
    while trail and elapsed - trail[0][0] > DITHER_FRAMES:
        trail.pop(0)
    jitter = (bool(trail) and elapsed - trail[0][0] >= DITHER_FRAMES
              and abs(trail[0][1] - x) + abs(trail[0][2] - y) <= JITTER_NET)
    if not jitter and (
            not hostiles or any(h.get("giant") for h in hostiles) or box is None
            or obs.get("room") != _dither["room"] or count < _dither["count"]
            or max(box[1], x) - min(box[0], x) > DITHER_BOX
            or max(box[3], y) - min(box[2], y) > DITHER_BOX):
        _dither.update(box=[x, x, y, y], since=elapsed, count=count,
                       room=obs.get("room"),
                       hp0={h.get("slot"): h.get("hp", 0) for h in hostiles})
        return action
    if box is not None:
        box[0], box[1] = min(box[0], x), max(box[1], x)
        box[2], box[3] = min(box[2], y), max(box[3], y)
    _dither["count"] = count
    if jitter or elapsed - _dither["since"] >= DITHER_FRAMES:
        trail.clear()
        target = _dither_nearest(obs, elapsed)
        key = _target_key(obs, target)
        first = key
        if key in _trips and target.get("hp", 0) >= _trips[key]:
            _shun(obs, target, elapsed)     # #1052: tripped twice, no damage
            target = _dither_nearest(obs, elapsed)
            key = _target_key(obs, target)
        elif (target.get("slot") in _dither["hp0"]
              and target.get("hp", 0) >= _dither["hp0"][target.get("slot")]):
            # #1141: the first trip on a target that took no damage while the
            # hero stayed in one spot (the box or the jitter net) for the
            # whole window: the pilot spent DITHER_FRAMES lining up a shot it
            # never got, and a detour only repeats it. Easy Corvin stepped
            # UP/DOWN at x 206 in stage-4 room 102 under a body bobbing 8 px
            # off its lane behind cover; the detour walked out and back, and
            # the second trip shunned it ~840 frames in (pos_stall at 600).
            _shun(obs, target, elapsed)
            target = _dither_nearest(obs, elapsed)
            key = _target_key(obs, target)
        _trips[key] = target.get("hp", 0)
        _dither.update(box=None, detour=target.get("slot"), deferred=0)
        if (key == first and _shunned.get(key, -1) > elapsed
                and detour_too_close(obs, target)):
            # #1610: the shun left this body the only pick (every hostile
            # shunned: the nearest wins), and it is on the hero, so a detour
            # would only hand back the routed beat (DETOUR_DEFER_LIMIT). Step
            # off it now instead. A body at range still gets its detour: the
            # route to a firing pose is a real change of plan.
            escape = _dither_escalate(obs, action, elapsed, target)
            if escape is not None:
                return escape
        if _dither["detour"] is not None and "class_id" in obs:
            beat = _dither_detour(obs, action, elapsed)
            if beat is not None:
                _dither["commit"] = DETOUR_FRAMES - 1
                return beat
        _dither["detour"] = None
        escape = _dither_escape(obs, _dither["last_pad"], elapsed)
        if escape:
            _dither.update(commit=DITHER_COMMIT - 1, pad=escape)
            return (action & ~0x0F) | escape
    return action


# #883: Riftwild routing. A field's exits are not gold doors: room.c leaves
# a world screen wherever the boundary tile is BGT_PATH on a side whose
# `edges` bit (1 << dir) is set in the generated 6x6 overworld grid. The
# room router only knew tile 3 at the 20x17 door columns, so on a field it
# found no exit and cycled directions (50/50 Riftwild QA runs, no progress).
# The route follows the mission spine the compass shows: the region's
# Warden first, then its woken arch (regional_riftwild.c).
BGT_PATH = 36
BGT_PORTAL = 34
WORLD_W = 6
WORLD_GUARDS = (3, 17, 29)
WORLD_GATES = (8, 21, 34)
WORLD_GUARD_BITS = (0x04, 0x08, 0x10)
WORLD_GATE_CELL = (10, 8)       # procgen.c: room_tilemap[8][10] = BGT_PORTAL
_blocked_world_edges: set = set()
_world_edges_cache: list | None = None
# The first observations on a new screen still carry the previous screen's
# tiles and pose (the field streams in behind DISPLAY_OFF), and routing on
# them struck live exits (14 N/E after arriving from 8). Hold that long.
WORLD_SETTLE_CALLS = 8
# run_state.h: world_screen 36 and up is a Rift den (a compact room); the
# 36 Riftwild fields below it are always ROOM_WIDE_W x ROOM_WIDE_H tiles.
RIFT_DEN_SCREEN_BASE = 36
_world_arrival = {"screen": None, "calls": 0}


def world_edges() -> list[int]:
    """The 36 `edges` masks of the generated Riftwild grid (codegen output)."""
    global _world_edges_cache
    if _world_edges_cache is None:
        text = (ROOT / "src/generated/zelda_overworld.c").read_text()
        grid = text.split("_zelda_grid_1[36] = {", 1)[1].split("};", 1)[0]
        edges = [int(m) for m in re.findall(r"\.edges=(\d+)", grid)]
        if len(edges) != WORLD_W * WORLD_W:
            raise RuntimeError(f"zelda_overworld.c: {len(edges)} edges, want 36")
        _world_edges_cache = edges
    return _world_edges_cache


def world_goal_screen(obs: dict) -> tuple[int, bool]:
    """(goal screen, is the woken arch) for the current region step,
    mirroring regional_riftwild.c current_region_step()."""
    step = (max(obs.get("bosses", 1), 1) - 1) % 3
    cleared = bool(obs.get("riftwild_flags", 0) & WORLD_GUARD_BITS[step])
    return (WORLD_GATES[step], True) if cleared else (WORLD_GUARDS[step], False)


def world_next_dir(screen: int, goal: int) -> int | None:
    """First cardinal step of a shortest path over the open graph edges."""
    edges = world_edges()
    if not 0 <= screen < WORLD_W * WORLD_W:
        return None
    parent = {screen: None}
    queue = [screen]
    for cur in queue:
        if cur == goal:
            break
        x, y = cur % WORLD_W, cur // WORLD_W
        for d, (dx, dy) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
            nx, ny = x + dx, y + dy
            if (edges[cur] >> d) & 1 and 0 <= nx < WORLD_W and 0 <= ny < WORLD_W \
                    and (cur, d) not in _blocked_world_edges:
                nxt = ny * WORLD_W + nx
                if nxt not in parent:
                    parent[nxt] = (cur, d)
                    queue.append(nxt)
    if goal not in parent or goal == screen:
        return None
    node = goal
    while parent[node][0] != screen:
        node = parent[node][0]
    return parent[node][1]


def world_edge_goals(tiles: list[int], room_w: int, room_h: int,
                     direction: int) -> list[tuple[int, int]]:
    """Grid-aligned poses whose push crosses an open boundary path tile
    (room.c door detection: N/S read column (x+8)>>3, E/W row (y+12)>>3)."""
    if direction == 0:
        return [(x, 1) for x in range(room_w - 1) if tiles[x] in (3, BGT_PATH)]
    if direction == 2:
        # The push down sets both feet columns (x, x + 1) on the last row,
        # so the second must be walkable too, not a tree beside the path.
        row = (room_h - 1) * room_w
        return [(x, room_h - 2) for x in range(room_w - 1)
                if tiles[row + x] in (3, BGT_PATH)
                and tiles[row + x + 1] in _move["walkable"]]
    col = room_w - 1 if direction == 1 else 0
    return [(room_w - 2 if direction == 1 else 0, y) for y in range(room_h - 1)
            if tiles[y * room_w + col] in (3, BGT_PATH)]


def route_world(obs: dict) -> int | None:
    """Walk a Riftwild field toward the next screen on the mission spine, or
    onto the woken arch. None when there is no route (the caller falls back
    to the room router)."""
    screen = obs.get("world_screen", 0xFF)
    if _world_arrival["screen"] != screen:
        _world_arrival.update(screen=screen, calls=0)
    tiles, room_w, room_h = observation_grid(obs)
    if screen < RIFT_DEN_SCREEN_BASE and (room_w, room_h) != (ROOM_WIDE_W,
                                                              ROOM_WIDE_H):
        # #979: every field is the full wide grid. Leaving a Colossus arena,
        # world_screen named the field while the grid was still the 28x17
        # arena for longer than WORLD_SETTLE_CALLS. The BFS on it reached no
        # field edge, struck every exit of screen 8 (or 21) for the rest of
        # the state, and the pilot circled the field's corner for 4,000+
        # frames. Hold until the field streams in, then settle afresh.
        _world_arrival.update(screen=None, calls=0)
        return 0
    _world_arrival["calls"] += 1
    if _world_arrival["calls"] <= WORLD_SETTLE_CALLS:
        return 0
    goal, is_gate = world_goal_screen(obs)
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    if screen == goal:
        if not is_gate:
            # The Warden's field: the hostile branch fights it once it shows.
            # Until then hold the arrival pose rather than wander off-screen.
            return 0
        # room.c takes the portal when the feet centre (x + 8, y + 12) is on
        # it: x 72..79, y 52..59 for the arch at (10, 8). Terrain may fill
        # the tile east of it (a pond beside gate 21 after stage 8 kept the
        # aligned cell (10, 8) from ever reading open), so approach from
        # whichever neighbouring cell is open and finish pixel by pixel.
        ax, ay = WORLD_GATE_CELL
        if 8 * ax - 8 <= obs["x"] <= 8 * ax - 1 and 8 * ay - 12 <= obs["y"] <= 8 * ay - 5:
            return 0
        goals = {c for c in ((ax, ay), (ax - 1, ay))
                 if cell_open(tiles, room_w, room_h, *c)}
        if start in goals or not goals:
            tx, ty = 8 * ax - 7, 8 * ay - 8
            for step in (axis_action(tx - obs["x"], 0) if tx != obs["x"] else 0,
                         axis_action(0, ty - obs["y"]) if ty != obs["y"] else 0):
                if step:
                    dx, dy = pad_delta(step)
                    if pose_open(obs, obs["x"] + dx, obs["y"] + dy):
                        return step
            if start in goals:
                return axis_action(tx - obs["x"], ty - obs["y"])
            return None
        found, parent = _bfs(tiles, room_w, room_h, start, goals)
        if found is None:
            return None
        while parent[found] != start:
            found = parent[found]
        return grid_step_action(obs, start, found[0] - start[0], found[1] - start[1])
    if not cell_open(tiles, room_w, room_h, *start):
        # Shoved off the grid (a knockback, a slide past a corner): the BFS
        # reaches nothing from here, which would strike every side at once.
        return None
    # Try graph routes until one leaves through an exit this pose can reach;
    # a side cut off by water or a closed tool gate is struck for this state.
    for _ in range(4):
        direction = world_next_dir(screen, goal)
        if direction is None:
            return None
        goals = set(world_edge_goals(tiles, room_w, room_h, direction))
        found, parent = _bfs(tiles, room_w, room_h, start, goals)
        if found is not None:
            break
        _blocked_world_edges.add((screen, direction))
    else:
        return None
    if start in goals:
        dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[direction]
        # The cart crosses a N/S edge on column (x + 8) >> 3 and an E/W
        # edge on row (y + 12) >> 3 (room.c), not on this BFS cell. Wolfkin
        # pushed UP at x = 101 for 3600+ frames on screen 27: its cell was
        # path, the cart's column was grass (#940). Line up first.
        ax, ay = start[0] * 8 - 2, start[1] * 8 - 8
        if dy and (obs["x"] + 8) >> 3 != start[0] and obs["x"] != ax:
            step = ACTION_RIGHT if obs["x"] < ax else ACTION_LEFT
            if pose_open(obs, obs["x"] + pad_delta(step)[0], obs["y"]):
                return step
        if dx and (obs["y"] + 12) >> 3 != start[1] and obs["y"] != ay:
            step = ACTION_DOWN if obs["y"] < ay else ACTION_UP
            if pose_open(obs, obs["x"], obs["y"] + pad_delta(step)[1]):
                return step
        return grid_step_action(obs, start, dx, dy)
    while parent[found] != start:
        found = parent[found]
    return grid_step_action(obs, start, found[0] - start[0], found[1] - start[1])


# #1597: a village is a 3x3 grid of streets on one room counter, left only
# by the arrival square's north gate (town_layout.c). route_to_exit's door
# choice is per room, so in a village it picked a street door by the clock
# and walked village 2's road end to end, up to five times, before the gate
# came up. In a village the pilot takes the next door on the shortest street
# path to the arrival square, then the gate. The links come from the cart's
# own table, both villages.
TOWN_GATE, TOWN_NO_LINK = 0xFE, 0xFF


@lru_cache(maxsize=1)
def town_links() -> tuple:
    """town_layout.c's links[2][9][4]: each street's neighbour N, E, S, W."""
    text = (Path(__file__).resolve().parent.parent
            / "src/game/town_layout.c").read_text()
    body = text[text.index("links[2][TOWN_SCREENS][4]"):]
    body = body[:body.index("};")]
    rows = re.findall(r"\{\s*([GX\d]+)\s*,\s*([GX\d]+)\s*,\s*([GX\d]+)\s*,\s*([GX\d]+)\s*\}",
                      body)
    value = {"G": TOWN_GATE, "X": TOWN_NO_LINK}
    cells = [tuple(value.get(v, None) if v in value else int(v) for v in row) for row in rows]
    assert len(cells) == 18, f"town_layout.c links: {len(cells)} rows, want 18"
    return (tuple(cells[:9]), tuple(cells[9:]))


def town_exit_dir(room: int, screen: int) -> int | None:
    """The door (0 N .. 3 W) on the shortest street path to the gate, or None."""
    links = town_links()[1 if room > 63 else 0]     # town_layout.c village()
    if not 0 <= screen < len(links):
        return None
    dist = {0: 0}
    frontier = [0]
    while frontier:
        nxt = []
        for s in frontier:
            for t in range(len(links)):
                if t not in dist and s in links[t]:
                    dist[t] = dist[s] + 1
                    nxt.append(t)
        frontier = nxt
    if screen == 0:
        return links[0].index(TOWN_GATE)
    if screen not in dist:
        return None
    best = [d for d, t in enumerate(links[screen])
            if t < len(links) and dist.get(t, 99) == dist[screen] - 1]
    return best[0] if best else None


def route_to_exit(obs: dict, elapsed: int) -> int:
    """Path a champion-sized footprint to a non-return boundary door."""
    if obs.get("world_mode"):
        action = route_world(obs)
        if action is not None:
            return action
    tiles, room_w, room_h = observation_grid(obs)

    edge_goals = {
        0: [(x, 1) for x in (9, 10) if tiles[x] == 3],
        1: [(room_w - 2, y) for y in (8, 9)
            if tiles[y * room_w + room_w - 1] == 3],
        2: [(x, room_h - 2) for x in (9, 10)
            if tiles[(room_h - 1) * room_w + x] == 3],
        3: [(0, y) for y in (8, 9) if tiles[y * room_w] == 3],
    }
    entered = obs.get("entered_from", 0xFF)
    back = ((entered + 2) & 3) if entered != 0xFF else 0xFF
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    # #720: only aim for doors this pose can reach. A forward door behind
    # cover (a sealed sanctuary door, the far side of a split court) used to
    # pin the hero against a wall for the rest of the run. Prefer reachable
    # forward doors, then the way back, then (if nothing is reachable) the
    # old ordering.
    _, reachable = _bfs(tiles, room_w, room_h, start, set())
    room = obs.get("room")
    town = obs.get("town_screen")
    if town is not None:
        room = (room, town)         # one key per village street (#1597)
    doors = [direction for direction in range(4) if edge_goals[direction]]
    doors = [d for d in doors if (room, d) not in _blocked_doors] or doors
    way = town_exit_dir(obs.get("room"), town) if town is not None else None
    if way in doors and any(g in reachable for g in edge_goals[way]):
        doors = [way]
    candidates = ([d for d in doors if d != back
                   and any(g in reachable for g in edge_goals[d])]
                  or [d for d in doors
                      if any(g in reachable for g in edge_goals[d])]
                  or [d for d in doors if d != back] or doors)
    if not candidates:
        return (ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT, ACTION_UP)[
            (elapsed // 240) & 3]
    direction = candidates[(elapsed // 900) % len(candidates)]
    goals = set(edge_goals[direction])
    if start in goals:
        key = (room, direction, obs["x"], obs["y"])
        if _door_push["key"] != key:
            _door_push.update(key=key, since=elapsed)
        elif elapsed - _door_push["since"] >= DOOR_PUSH_FRAMES:
            _blocked_doors.add((room, direction))
        dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[direction]
        return grid_step_action(obs, start, dx, dy)

    found, parent = _bfs(tiles, room_w, room_h, start, goals)
    if found is None:
        goal = min(goals, key=lambda item: abs(item[0] - start[0])
                   + abs(item[1] - start[1]))
        step = axis_action(goal[0] - start[0], goal[1] - start[1])
        dx, dy = pad_delta(step)
        return step if pose_open(obs, obs["x"] + dx, obs["y"] + dy) else 0
    while parent[found] != start:
        found = parent[found]
    dx, dy = found[0] - start[0], found[1] - start[1]
    return grid_step_action(obs, start, dx, dy)


# Whether the last route_to_hostile(min_reach=...) call found a lane at or
# beyond min_reach. Read straight after the call (#912).
_route_outside = {"found": False}

# #1146: a Mirror Moth (content/src/enemies.rs MIRROR_MOTH, enemy_mirror.c)
# steps one pixel against the hero's own motion every third frame the hero
# moves. route_to_hostile planned firing poses at its pixel, so each step
# toward a pose slid the moth the other way, the goal set swapped sides (32
# poses at y 149, 53 at 150; 68 at x 133, 41 at x 136) and the route turned
# back: Picsean shuttled 4-14 px for 600+ frames in the stage-4 court (room
# 67), and the dither breaker's detour chased the same moth. With the hero at
# h and the moth at m, a walk of d moves it d/3 back, so they line up at
# (3m + h) / 4 on each axis, and that point stays put while the hero walks
# toward it. Plan against it; the caller's own lane test still reads the real
# moth, so the hero fires once the lane is really there. A moth pinned on an
# axis (enemy_try_step refuses the wall it would step into: the court's
# south-east corner) does not slide back, and the point then crept with the
# hero (a 2 px shuffle under it for 600 frames). An axis on which the hero has
# moved MIRROR_PINNED_PX since the moth last moved on it is planned at the
# moth's own pixel, and so is a moth whose meeting point gave a pose with no
# real lane (it held there), for MIRROR_REAL_HOLD loop passes.
ENEMY_MIRROR_MOTH = 16
MIRROR_PINNED_PX = 6
MIRROR_SEEN_GAP = 60
MIRROR_REAL_HOLD = 120   # loop passes a moth stays planned at its own pixel
_mirror_seen: dict = {}
_mirror_real: dict = {}


def _mirror_key(obs: dict, enemy: dict) -> tuple:
    return (obs.get("room"), obs.get("world_screen"), obs.get("world_mode"),
            enemy.get("slot"))


def _mirror_axis_free(obs: dict, enemy: dict, axis: str) -> bool:
    """Has this moth moved on ``axis`` since the hero last travelled
    MIRROR_PINNED_PX on it (or is it too early to tell)?"""
    key = (*_mirror_key(obs, enemy), axis)
    counter = obs.get("loop_counter")
    seen = _mirror_seen.get(key)
    if (seen is None or counter is None or seen["moth"] != enemy[axis]
            or ((counter - seen["counter"]) & 0xFFFF) > MIRROR_SEEN_GAP):
        _mirror_seen[key] = {"hero": obs[axis], "moth": enemy[axis], "counter": counter}
        return True
    seen["counter"] = counter
    # Latched: once the hero has travelled MIRROR_PINNED_PX on this axis with
    # the moth still, the axis stays pinned until the moth moves on it. A
    # moth that is off screen does not tick at all, and the plain threshold
    # flipped at the 6 px line: stage-4 room 78 (seed 0x1A2B3C4D) routed up
    # toward the moth at 86, down toward the meeting point at 85, and the
    # hero shuttled 2 px for 3,000+ frames (QA sweep, beta113).
    if seen.get("pinned") or abs(obs[axis] - seen["hero"]) >= MIRROR_PINNED_PX:
        seen["pinned"] = True
        return False
    return True


def route_target(obs: dict, enemy: dict) -> dict:
    """``enemy`` as route_to_hostile should plan against it (see above)."""
    if enemy.get("kind") != ENEMY_MIRROR_MOTH:
        return enemy
    counter = obs.get("loop_counter")
    since = _mirror_real.get(_mirror_key(obs, enemy))
    if (since is not None and counter is not None
            and ((counter - since) & 0xFFFF) <= MIRROR_REAL_HOLD):
        return enemy
    out = dict(enemy)
    for axis in ("x", "y"):
        if _mirror_axis_free(obs, enemy, axis):
            out[axis] = (3 * enemy[axis] + obs[axis]) // 4
    return out if out != enemy else enemy


def onto_kiln(obs: dict, pad: int, travel: int = 2) -> bool:
    """#1480: does `pad` carry the hero centre from outside the Kiln King's
    contact box (kiln.c body_touches_player: x+4..x+60, y+12..y+46) into it
    within `travel` px? Already inside, kiln_escape steers."""
    box = next((h["kiln_box"] for h in obs.get("hostiles", ()) if "kiln_box" in h), None)
    if box is None:
        return False
    bx, by = box
    cx, cy = obs["x"] + 8, obs["y"] + 12

    def inside(x, y):
        return bx + 4 <= x < bx + 60 and by + 12 <= y < by + 46

    if inside(cx, cy):
        return False
    dx, dy = pad_delta(pad)
    return any(inside(cx + dx * k, cy + dy * k) for k in range(1, travel + 1))


# How far off a shut body the pilot's steps stop. The ones that jump or walk
# (Harkstone, the bosses drawn as sprites) get a wide berth, and a wider one
# from Wolfkin's stab: its lunge is all i-frames and ends where it began, but
# its tap walks 1-2 px each time. A wall of a body ("solid") stays put and is
# struck while it is shut: stop at its edge, a busy pass's walk off it. At 8 px
# Wolfkin stood 2 px out of its own reach of the Sun Golem for whole fights.
SHUT_BODY_WALK, SHUT_BODY_STAB, SOLID_BODY_STEP = 8, 16, 4
SHUT_BODIES = ("harkstone", "solid", "body")


def onto_shut_body(obs: dict, pad: int, travel: int, kinds=SHUT_BODIES) -> bool:
    """#1828: does `pad` carry the hero centre into a body that hurts now:
    Harkstone's shut stone, the shut Rimeweaver, Bogheart or Sun Golem, or a
    boss drawn as sprites (Briar's shut crown, Duskharrow, The Unnamer)?
    Wolfkin's stabs at the shut stone crept into it from the pilot's margin:
    58% of the touches it took there. Already inside, evasion steers."""
    boxes = [h for h in obs.get("hazards", ())
             if h["kind"] in kinds and not h["delay"]]
    if not boxes:
        return False
    cx, cy = obs["x"] + 8, obs["y"] + 12

    def inside(x, y):
        return any(h["x0"] <= x < h["x1"] and h["y0"] <= y < h["y1"] for h in boxes)

    if inside(cx, cy):
        return False
    dx, dy = pad_delta(pad)
    return any(inside(cx + dx * k, cy + dy * k) for k in range(1, travel + 1))


def onto_solid_body(obs: dict, pad: int, travel: int = SOLID_BODY_STEP) -> bool:
    return onto_shut_body(obs, pad, travel, ("solid",))


# Room a hero with range keeps from a shut solid body, px from the hero's
# centre to its edge. A slipped thumb walks up to 8 px and a touch costs a
# heart: fought from 2-6 px, slips were nine in ten of the body hits there.
SOLID_ROOM = 14
SOLID_ROOM_LEAST = 10            # closer than this, walk back out to SOLID_ROOM
_solid_room = {"out": False}

# #1970: frames, since the hero last had a lane, in which its route led into a
# solid body and evade_filter held it. Wolfkin's nearest stab at the Sun Golem's
# side lies inside the stop, so it stood there for the rest of the fight. After
# SOLID_WALL_FRAMES the route takes only poses and cells outside the stop.
SOLID_WALL_FRAMES = 120
_solid_wall = {"n": 0}


def solid_gap(obs: dict, x: int, y: int) -> int | None:
    """px from the hero centre at pose (x, y) to a shut solid body."""
    gaps = [max(h["x0"] - x - 8, x + 9 - h["x1"], h["y0"] - y - 12, y + 13 - h["y1"])
            for h in obs.get("hazards", ()) if h["kind"] == "solid" and not h["delay"]]
    return min(gaps, default=None)


def solid_stand_off(obs: dict, lane: int) -> int:
    """The pad that takes a hero with range back out to SOLID_ROOM, or 0. Back
    along its firing `lane` if that helps, so that the lane stays open."""
    here = solid_gap(obs, obs["x"], obs["y"])
    if here is None or here >= SOLID_ROOM:
        _solid_room["out"] = False
        return 0
    if here < SOLID_ROOM_LEAST:
        _solid_room["out"] = True
    if not _solid_room["out"]:
        return 0

    def after(pad):
        x, y = _path(obs, pad)[3]
        return -99 if hazard_score(obs, x, y) else solid_gap(obs, x, y)

    back = (lane << 2 | lane >> 2) & 0x0F
    best = max(((back,) if back else ()) + _CANDIDATES, key=after)
    return best if after(best) > here else 0


def golem_from_range(obs: dict, enemy: dict, reach: int, elapsed: int) -> int | None:
    """The shut Sun Golem for a hero with range: strike from SOLID_ROOM off.
    None: he lies open, or no spot that far has a lane."""
    gap = solid_gap(obs, obs["x"], obs["y"])
    if gap is None:
        return None
    lane = hostile_firing_action(obs, enemy, reach)
    out = solid_stand_off(obs, lane)
    if out:
        return out
    if not lane:
        return route_to_hostile(
            obs, enemy, reach, 0,
            lambda x, y: solid_gap(obs, x, y) >= SOLID_ROOM) or None
    if hazard_score(obs, obs["x"], obs["y"]):
        return None
    if elapsed % 180 < 4 and obs["mp"] >= 1:
        return lane | ACTION_B
    # Tap the pad only to turn: every aim tap walks 1-2 px in.
    turn = KILN_FACE.get(lane) != obs.get("facing")
    return (lane | ACTION_A) if turn and elapsed % 8 < 2 else ACTION_A


def solid_clear(obs: dict, x: int, y: int) -> bool:
    """Is pose (x, y) outside every solid body's stop (#1970)?"""
    gap = solid_gap(obs, x, y)
    return gap is None or gap > SOLID_BODY_STEP


def make_room(obs: dict, pad: int) -> int:
    """#1828: the step back from a solid body the hero has crept up to (an aim
    tap walks 1-2 px), when aim tap `pad` has no room left; 0 when A alone does.
    A hero turned away by a dodge has to turn back, or fires at nothing for the
    rest of the fight, and A alone is Wolfkin's spin, not the stab."""
    if obs.get("class_id") != 0 and KILN_FACE.get(pad) == obs.get("facing"):
        return 0
    dx, dy = pad_delta(pad)
    x, y = obs["x"] - dx, obs["y"] - dy
    if not pose_open(obs, x, y) or hazard_score(obs, x, y):
        return 0
    return (pad << 2 | pad >> 2) & 0x0F         # up 1, right 2, down 4, left 8


def off_shut_body(obs: dict, action: int) -> int:
    """#1828: `action` without the pad bits that walk into a shut body."""
    pad = action & 0x0F
    reach = (SHUT_BODY_STAB if action & ACTION_A and obs.get("class_id") == 0
             else SHUT_BODY_WALK)

    def blocked(move):
        return (onto_shut_body(obs, move, reach, ("harkstone", "body"))
                or onto_solid_body(obs, move))

    for bit in DIR_ACTIONS:
        if action & bit and blocked(bit):
            action &= ~bit
    if action & 0x0F and blocked(action & 0x0F):
        action &= ~0x0F
    if (pad and action & ACTION_A and not action & 0x0F
            and onto_solid_body(obs, pad)):
        back = make_room(obs, pad)
        if back:
            return (action & ~ACTION_A) | back
    return action


# A pad direction's player.facing (player.h: FACE_S 0, E 1, N 2, W 3).
KILN_FACE = {ACTION_DOWN: 0, ACTION_RIGHT: 1, ACTION_UP: 2, ACTION_LEFT: 3}


def kiln_in_brick(x: int, y: int, box: tuple, opened: bool) -> bool:
    """kiln.c armor(): a shot point (centre) the Kiln King's brick stops:
    below the brick line and inside the body, but not in the open door."""
    bx, by = box
    if not (bx + 4 <= x < bx + 60 and by + 12 <= y < by + 46):
        return False
    # The open door and its sill (kiln.c: door columns from the door's top).
    return not (opened and bx + 22 <= x < bx + 42 and y >= by + 24)


def kiln_lane_clear(obs: dict, spot: dict, reach: int, px: int, py: int,
                    box: tuple, opened: bool, soft: bool = False) -> bool:
    """#1480: the lane from pose (px, py) at ``spot`` carries a shot to it
    without brick in the way, and the pose is not inside the kiln."""
    bx, by = box
    if bx - 4 <= px + 8 < bx + 64 and by + 4 <= py + 12 < by + 50:
        return False
    aim = hostile_firing_action(obs, spot, reach, player_x=px, player_y=py)
    dx = (1 if aim & ACTION_RIGHT else 0) - (1 if aim & ACTION_LEFT else 0)
    dy = (1 if aim & ACTION_DOWN else 0) - (1 if aim & ACTION_UP else 0)
    if not (dx or dy):
        return False
    x, y = px + 6, py + 6
    w, h = spot["hitbox"] >> 4, spot["hitbox"] & 15
    for _ in range(0, reach + 24, 2):
        if spot["x"] <= x < spot["x"] + w and spot["y"] <= y < spot["y"] + h:
            return True
        if kiln_in_brick(x, y, box, opened):
            # A backdraft's soft brick takes the shot (kiln.c armor).
            return soft
        x += 2 * dx
        y += 2 * dy
    return False


WYRM_REAR, WYRM_BITE, WYRM_INHALE, WYRM_BREATH = 2, 3, 6, 8
WYRM_WAIT_Y = 72
WYRM_ARENA_H = 136      # mid-room: a stuck head then leaves floor under it
# frost_wyrm.c icicles_tick: an icicle hits a hero whose centre (x + 8,
# y + 12) is within 8 px of its mark on both axes.
WYRM_ICICLE_HIT = 9
WYRM_MARK_NEAR = 12     # the pilot leaves a mark this close (a margin)
WYRM_MARK_STEP = 12
_WYRM_MARK_STEPS = ((ACTION_DOWN, 0, 1), (ACTION_UP, 0, -1), (ACTION_RIGHT, 1, 0),
                    (ACTION_LEFT, -1, 0), (ACTION_DOWN | ACTION_RIGHT, 1, 1),
                    (ACTION_DOWN | ACTION_LEFT, -1, 1), (ACTION_UP | ACTION_RIGHT, 1, -1),
                    (ACTION_UP | ACTION_LEFT, -1, -1))


def wyrm_mark_step(marks, px: int, py: int, open_at=None) -> int:
    """#1628: the step off the icicle marks. A step was clear only 12 px
    from every mark (the cart hits within 8), and Act II+ drops two aimed
    icicles 16 px apart on the hero's row, so Down failed that test and the
    pilot took Up: into the stuck head's body, a press the cart (and the
    pilot's own wall filter) refuses. The hero stood on the mark, no key
    held, until the icicle fell (Picsean and Corvin in Act III, room 86).
    Only walkable steps (open_at: the cart's step test, the standing
    body's statue box included) count; of those, the first that leaves every hit box, else the one that
    ends farthest from the marks."""
    cx, cy = px + 8, py + 12
    best, best_d = None, -1
    for act, ux, uy in _WYRM_MARK_STEPS:
        sx, sy = ux * WYRM_MARK_STEP, uy * WYRM_MARK_STEP
        if open_at is not None and not (open_at(px + sx // 2, py + sy // 2)
                                        and open_at(px + sx, py + sy)):
            continue
        d = min(max(abs(cx + sx - mx), abs(cy + sy - my)) for mx, my in marks)
        if d >= WYRM_ICICLE_HIT + 1:
            return act
        if d > best_d:
            best, best_d = act, d
    return best if best is not None else ACTION_DOWN


# The heroes whose A shot crosses a room (FIRE_RANGES 96): Corvin, Picsean.
# A boss routine that walks to one firing spot takes them further back.
ROOM_RANGE = (2, 3)
WYRM_BACK = 12            # px further from the Wyrm's head and eyes


# Rimeweaver's body is 80 px wide and only the head's 32 columns bite. The hero
# waits just outside the jaws, this far from the body's left edge.
WYRM_WAIT_LEFT, WYRM_WAIT_RIGHT = 2, 64
WYRM_X0, WYRM_X1 = 8, 200           # the arena's floor, hero x


def wyrm_room(bx: int, side: int) -> bool:
    """The floor beside the body on `side` (-1 left, 1 right) holds a hero."""
    return bx - 14 >= WYRM_X0 if side < 0 else bx + 79 <= WYRM_X1


def wyrm_under_jaws(bx: int, px: int) -> bool:
    return px + 13 >= bx + 20 and px + 2 < bx + 60


def wyrm_wait_x(bx: int, px: int) -> int:
    """Where to wait between moves: beside the jaws, on the hero's side of the
    head if there is floor beyond it. The pilot used to wait right under the
    head and count on leaving the moment it reared: 24 px in the 32-tick tell,
    which nobody with a reaction time can do."""
    side = -1 if px + 8 < bx + 40 else 1
    if not wyrm_room(bx, side):
        side = -side
    return bx + (WYRM_WAIT_LEFT if side < 0 else WYRM_WAIT_RIGHT)


def wyrm_way_out(bx: int, px: int) -> int:
    """Out of a lunge: off the jaws by the nearer side, then on out from under
    the coils, which cost a heart too, where there is floor beyond them."""
    side = -1 if px + 8 < bx + 40 else 1
    under_body = px + 13 >= bx and px + 2 < bx + 80
    if wyrm_under_jaws(bx, px) or (under_body and wyrm_room(bx, side)):
        return ACTION_LEFT if side < 0 else ACTION_RIGHT
    return 0


def wyrm_action(w: dict, px: int, py: int, elapsed: int, open_at=None,
                facing: int | None = None, back: int = 0) -> int | None:
    """#1505: the Frost Wyrm's body is armour and bites down the 80 px column
    to the hero's row, so the pilot steps out of the column at the tell (and
    out of the breath's fan), then shoots up from under the stuck head. It
    waits beside the jaws (wyrm_wait_x), swaying off an icicle's mark, and
    fires at the throat while the wyrm inhales. In the whiteout it shoots
    the eyes from just south of where the body would surface round them.
    ``back`` moves the firing spots that many px south (WYRM_BACK)."""
    cx, cy = px + 8, py + 12
    marks = w.get("icicles", ())
    if any(abs(cx - mx) < WYRM_MARK_NEAR and abs(cy - my) < WYRM_MARK_NEAR
           for mx, my in marks):
        # On a mark (they fall in ~40 ticks, from Act II in a row).
        return wyrm_mark_step(marks, px, py, open_at)
    if w["eyes"] is not None:
        gx, gy, fire = w["eyes"][0] - 1, w["eyes"][1] + 16 + back, True
    else:
        bx, by, mode = w["x"], w["y"], w["mode"]
        if mode in (WYRM_REAR, WYRM_BITE):
            return wyrm_way_out(bx, px)
        if mode == WYRM_BREATH:
            # The breath fans out of the head: step clear of it, then hold.
            if wyrm_under_jaws(bx, px):
                return ACTION_LEFT if px + 8 < bx + 40 else ACTION_RIGHT
            return 0
        gx = bx + 32
        if w["open"] or mode == WYRM_INHALE:
            # #1828: the shut body hurts, so stand 4 px off an inhaling one.
            gy, fire = by + (44 if w["open"] else 48) + back, True
        else:
            gy, fire = WYRM_WAIT_Y, False
            gx = wyrm_wait_x(bx, px) + (-4 if elapsed % 64 < 32 else 4)
    gy = min(gy, WYRM_ARENA_H - 24)   # the south wall (mirrors the Lua clamp)
    if fire and abs(px - gx) <= 10 and py >= gy - 4 and elapsed % 2 == 0:
        # An aim tap also walks: held up, it walked into the throat (#1828).
        return ACTION_A if facing == KILN_FACE[ACTION_UP] else ACTION_UP | ACTION_A
    if py < gy - 2:
        return ACTION_DOWN
    if py > gy + 6:
        return ACTION_UP
    if px < gx - 2:
        return ACTION_RIGHT
    if px > gx + 2:
        return ACTION_LEFT
    return 0


BOG_SWELL, BOG_GASP = 1, 3          # bogheart.h BM_*
BOG_LOW = 20              # px under the firing spot a 48 px shot still reaches from


# #1575: the Bogheart arena (28x17 tiles) in hero-centre space, and the
# heart's half-width: a step off a spore mark must stay walkable.
BOG_CX, BOG_CY = (16, 208), (20, 124)
BOG_HALF_W = 48
_BOG_STEPS = ((ACTION_DOWN, 0, 1), (ACTION_LEFT, -1, 0), (ACTION_RIGHT, 1, 0),
              (ACTION_UP, 0, -1), (ACTION_DOWN | ACTION_LEFT, -1, 1),
              (ACTION_DOWN | ACTION_RIGHT, 1, 1), (ACTION_UP | ACTION_LEFT, -1, -1),
              (ACTION_UP | ACTION_RIGHT, 1, -1))


def bog_spore_step(marks, cx: int, cy: int, vx: int, foot_y: int) -> int:
    """The walkable way (eight, 14 px out) that ends farthest from every
    spore mark: not into a wall, nor up into the bark (a mark at the
    heart's foot or by a wall pinned the old four-way step in place)."""
    best, best_d = ACTION_DOWN, -1
    for act, ux, uy in _BOG_STEPS:
        # As far as the wall lets them: a step cut short by it still counts.
        # Dropped, it turned a hero at y 98 up and down on one mark (#1905).
        x = max(BOG_CX[0], min(cx + 14 * ux, BOG_CX[1]))
        y = max(BOG_CY[0], min(cy + 14 * uy, BOG_CY[1]))
        if (x, y) == (cx, cy):
            continue
        if abs(x - vx) < BOG_HALF_W and y < foot_y + 12:
            continue
        d = min(max(abs(x - mx), abs(y - my)) for mx, my in marks)
        if d > best_d:
            best, best_d = act, d
    return best


def bog_dry_ways(obs: dict, b: dict, low: int):
    """Bogheart's Act III flood lays up to eight 3x3 pools. None with no pool
    down, else ``way(gx, near, far)``: how to walk round them to a pose within
    4 px of column ``gx`` on a row ``near``..``far``, or up to ``low`` px
    below when pools cover those: (next press, 0 when there, None with no dry
    way; the lowest row that serves).

    The routines below walk straight at their spot, evade_filter drops a step
    into a pool, and nothing offered another way: Sauran stood at the arena's
    side for 3,000 frames while the valve opened and shut (#1882)."""
    pools = [h for h in obs.get("hazards", ()) if h["kind"] == "brand"]
    if not pools:
        return None
    tiles, room_w, room_h = observation_grid(obs)
    grow = HAZARD_MARGIN["brand"]
    swell = b["mode"] == BOG_SWELL and not b["open"]

    def wet(cx: int, cy: int) -> bool:
        return any(h["x0"] - grow <= cx < h["x1"] + grow
                   and h["y0"] - grow <= cy < h["y1"] + grow for h in pools)

    def dry(cell) -> bool:
        cx, cy = cell[0] * 8 + 6, cell[1] * 8 + 4   # the hero centre there
        side = abs(cx - b["vx"])
        return not (wet(cx, cy)
                    or side < BOG_HALF_W and cy < b["foot"] + 12       # the bark
                    or swell and side <= 56 and cy < b["foot"] + 32)   # the ring

    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    _, parent = _bfs(tiles, room_w, room_h, start, (), dry)

    def way(gx: int, near: int, far: int):
        # parent keeps _bfs's order, so the first match is the nearest.
        for last in (far, min(far + low, BOG_SOUTH)):
            cell = next((c for c in parent if abs(c[0] * 8 - 2 - gx) <= 4
                         and near <= c[1] * 8 - 8 <= last), None)
            if cell is not None:
                break
        else:
            return None, far
        ax, ay = start[0] * 8 - 2 - obs["x"], start[1] * 8 - 8 - obs["y"]
        if cell == start:                     # the last px: they fire within 6
            ax = ax if abs(obs["x"] - gx) > 6 else 0
            ay = 0 if near <= obs["y"] <= last else ay
            return axis_action(ax, ay) if ax or ay else 0, last
        while parent[cell] != start:
            cell = parent[cell]
        dx, dy = cell[0] - start[0], cell[1] - start[1]
        if wet(obs["x"] + 8 + 4 * dx, obs["y"] + 12 + 4 * dy) and (ax if dy else ay):
            return axis_action(ax if dy else 0, 0 if dy else ay), last   # line up
        return grid_step_action(obs, start, dx, dy), last
    return way


def bog_ripe(b: dict, px: int, py: int, spot, way):
    """The nearest ripe bladder the hero can get at, or None."""
    ripe = sorted(((x, y) for x, y, st in b["bladders"] if st >= 3),
                  key=lambda r: abs(r[0] - px) + abs(r[1] - py))
    return next((r for r in ripe if way is None or way(*spot(*r))[0] is not None), None)


def bog_action(b: dict, px: int, py: int, elapsed: int, way=None) -> int | None:
    """#1575: Bogheart's bark is armour and each beat thumps the rows at its
    foot, so the pilot waits below the ring and steps in under the valve
    while it is open (the slack after a thump, or a gasp), backing out on
    the swell. A ripe sap bladder is burst first (all burst: the gasp), from
    just south of it. Spore marks are stepped off like the Wyrm's icicles."""
    cx, cy = px + 8, py + 12
    # Right under the valve (the bark stops a climb there), and clear of the
    # thump's ring, the rows under the heart.
    foot_y, safe_y = b["foot"], b["foot"] + 24
    marks = b.get("spores", ())
    if any(abs(cx - mx) < 12 and abs(cy - my) < 12 for mx, my in marks):
        return bog_spore_step(marks, cx, cy, b["vx"], foot_y)
    # The ring is a tile wider than the heart each side.
    in_ring = py < safe_y - 4 and b["vx"] - 56 <= cx <= b["vx"] + 56
    ripe = bog_ripe(b, px, py, lambda x, y: (x, y + 16, y + 26), way)
    if b["mode"] == BOG_SWELL and not b["open"] and in_ring:
        return ACTION_DOWN                    # the tell: out of the ring first
    if ripe and b["mode"] != BOG_GASP:
        bx, by = ripe
        gx, gy, fire = bx, by + 18, True
        if abs(px - gx) > 10 and not way:
            gy = max(gy, safe_y)          # cross below the ring, then climb
    elif b["mode"] == BOG_SWELL and not b["open"]:
        gx, gy, fire = b["vx"] - 8, safe_y, False
    elif b["open"]:
        gx, gy, fire = b["vx"] - 8, foot_y, True
    else:
        gx, gy, fire = b["vx"] - 8, safe_y, False
        gx += -8 if elapsed % 64 < 32 else 8
    step, low = way(gx, gy - 2, gy + 8) if way else (None, gy)
    if fire and abs(px - gx) <= 6 and gy - 10 <= py <= max(low, gy + 10) \
            and elapsed % 2 == 0:
        return ACTION_UP | ACTION_A
    if step is not None:
        return step
    # Near the row already: line up first (the bark stops a climb short).
    if abs(py - gy) <= 8 and abs(px - gx) > 2:
        return ACTION_RIGHT if px < gx else ACTION_LEFT
    if py < gy - 2:
        return ACTION_DOWN
    if py > gy + 2:
        return ACTION_UP
    if px < gx - 2:
        return ACTION_RIGHT
    if px > gx + 2:
        return ACTION_LEFT
    return 0


BOG_WEB_BERTH = 4         # px a person keeps off a strand while they fight
BOG_WEB_IDLE = 9          # and with nothing else to do: a slip is not a hit


def bog_web_step(obs: dict, action: int | None) -> int | None:
    """Bogheart's root web (#1905): off a strand by the shortest way, and then
    no step back onto one until the roots are gone. `action` is the move the
    fight wants; between the strands it stands."""
    web = [h for h in obs.get("hazards", ()) if h["kind"] == "root"]
    if not web:
        return action

    def on(px: int, py: int, m: int = BOG_WEB_BERTH) -> bool:
        cx, cy = px + 8, py + 12
        return any(h["x0"] - m <= cx < h["x1"] + m and h["y0"] - m <= cy < h["y1"] + m
                   for h in web)

    px, py = obs["x"], obs["y"]
    if not on(px, py, HAZARD_MARGIN["root"]):
        pad = (action or 0) & 0x0F
        dx = bool(pad & ACTION_RIGHT) - bool(pad & ACTION_LEFT)
        dy = bool(pad & ACTION_DOWN) - bool(pad & ACTION_UP)
        x, y = px + 3 * dx, py + 3 * dy
        tight = HAZARD_MARGIN["root"]
        if not action and on(px, py, BOG_WEB_IDLE):
            for act, ux, uy in _BOG_STEPS:       # to the middle of the gap
                if any(not on(px + k * ux, py + k * uy, BOG_WEB_IDLE)
                       and not hazard_score(obs, px + k * ux, py + k * uy)
                       and pose_open(obs, px + k * ux, py + k * uy)
                       and not on(px + 3 * ux, py + 3 * uy, tight) for k in (3, 6, 9)):
                    return act
        if not pad or not (on(x, y, tight) or on(x, y) and not on(px, py)):
            return action
        bog = next((g["bog_target"] for g in obs["hostiles"] if g.get("bog_target")), None)

        def bad(x: int, y: int) -> int:
            """Spores there, and the ring the swelling heart is about to thump."""
            ring = (bog is not None and bog["mode"] == BOG_SWELL and not bog["open"]
                    and y < bog["foot"] + 20 and abs(x + 8 - bog["vx"]) <= 56)
            return hazard_score(obs, x, y) + ring

        if not bad(px, py):
            return action & ~0x0F
        # A spore or the ring under them: any other way off it that
        # keeps to the gap, and the tight way if there is none.
        for berth in (BOG_WEB_BERTH, tight):
            ways = [(bad(px + 14 * ux, py + 14 * uy), act)
                    for act, ux, uy in _BOG_STEPS
                    if all(pose_open(obs, px + k * ux, py + k * uy)
                           and not on(px + k * ux, py + k * uy, berth) for k in (4, 9, 14))]
            if ways and min(ways)[0] == 0:
                return min(ways)[1]
        return action & ~0x0F if on(x, y, tight) else action
    best = None
    for act, ux, uy in _BOG_STEPS:
        for far in range(2, 41, 2):
            x, y = px + far * ux, py + far * uy
            if not pose_open(obs, x, y):
                break
            if not on(x, y):
                # Spores and the heart's thump ring count as well.
                cost = far + 40 * (hazard_score(obs, x, y) > 0)
                if best is None or cost < best[0]:
                    best = cost, act
                break
    return best[1] if best else action


BOG_BACK = 16             # px south of the ring's safe row they shoot from
BOG_BACK_DEPTH = 10       # and the depth of that firing band
BOG_BACK_VESPINE = 2      # a shorter reach: just under the ring's rows
BOG_SOUTH = 112           # the lowest hero y used: spare floor below it


def bog_stand_back(b: dict, px: int, py: int, elapsed: int, way=None,
                   back: int = BOG_BACK) -> int:
    """bog_action for a room-range hero: shoot the valve and the ripe
    bladders from BOG_BACK px below the ring instead of from the heart's
    foot, where the curtains burst out on top of the hero. Corvin's
    average tier won 3 of 64 fights at the foot and 49 of 64 from here.
    Vespine's stings reach 48 px: BOG_BACK_VESPINE (#1905)."""
    cx, cy = px + 8, py + 12
    foot_y, safe_y = b["foot"], b["foot"] + 24
    marks = b.get("spores", ())
    if any(abs(cx - mx) < 12 and abs(cy - my) < 12 for mx, my in marks):
        return bog_spore_step(marks, cx, cy, b["vx"], foot_y)
    if (b["mode"] == BOG_SWELL and not b["open"] and py < safe_y - 4
            and b["vx"] - 56 <= cx <= b["vx"] + 56):
        return ACTION_DOWN                    # the tell: out of the ring first

    def spot(bx: int, by: int) -> tuple[int, int, int]:
        # Any row from just south of it to a screen's depth below, and never
        # in the ring for one that hangs beside the heart.
        near = max(by + 18, safe_y if abs(bx - b["vx"] + 8) < 56 else 0)
        return bx, near, max(near, min(by + 18 + back + 24, BOG_SOUTH))

    ripe = bog_ripe(b, px, py, spot, way)
    if ripe and b["mode"] != BOG_GASP:
        (gx, near, far), fire = spot(*ripe), True
    else:
        gx, fire = b["vx"] - 8, bool(b["open"])
        far = min(safe_y + back + BOG_BACK_DEPTH, BOG_SOUTH)
        near = min(safe_y + back, far - 2)
        if way and way(gx, near, far)[0] is None:
            near = safe_y                     # pools on that band: from above
        if not b["open"] and b["mode"] != BOG_SWELL:
            gx += -4 if elapsed % 64 < 32 else 4
    step = way(gx, near, far)[0] if way else None
    if fire and abs(px - gx) <= 6 and near - 2 <= py <= far + 2 and elapsed % 2 == 0:
        return ACTION_UP | ACTION_A
    if step is not None:
        return step
    if abs(px - gx) > 2 and near - 6 <= py <= far + 6:
        return ACTION_RIGHT if px < gx else ACTION_LEFT
    if py < near:
        return ACTION_DOWN
    if py > far:
        return ACTION_UP
    if px < gx - 2:
        return ACTION_RIGHT
    if px > gx + 2:
        return ACTION_LEFT
    return 0


def route_to_hostile(obs: dict, enemy: dict, max_range: int = 30,
                     min_reach: int = 0, lane_ok=None, allow=None) -> int:
    """Walk around hard cover until the primary attack has a clear lane
    (_route_to_lane). A Mirror Moth is planned at its meeting point first
    (#1146); a plan that holds there while the caller, which only routes
    without a real lane, still has none is planned again at the moth."""
    planned = route_target(obs, enemy)
    if planned is not enemy:
        step = _route_to_lane(obs, planned, max_range, min_reach, lane_ok, allow)
        if step:
            return step
        # Holding at the meeting point without a real lane: the moth did not
        # come to it. Plan at the moth for MIRROR_REAL_HOLD passes, or the
        # next step off the hold re-plans the meeting point and walks back.
        if obs.get("loop_counter") is not None:
            _mirror_real[_mirror_key(obs, enemy)] = obs["loop_counter"]
    return _route_to_lane(obs, enemy, max_range, min_reach, lane_ok, allow)


def _route_to_lane(obs: dict, enemy: dict, max_range: int = 30,
                   min_reach: int = 0, lane_ok=None, allow=None) -> int:
    """Walk around hard cover until the primary attack has a clear lane.

    ``min_reach`` is the caller's retreat distance. A firing pose closer than
    that is one the caller backs out of on arrival: Picsean (retreat 56,
    fire 96) shuttled a pixel either side of 56 px under a Frost Lancer for
    4000 frames (stage 4 room 77, #893). Prefer poses outside it; keep the
    nearer goals when there are none.

    ``lane_ok(px, py)``, when given, also gates a goal pose: a lane the
    weapon has but whose shot cover stops (#1480's kiln brick).

    ``allow(cell)``, when given, gates every cell the walk crosses (#1599:
    around Briar Crown's live hedge, which evade_filter will not walk into).
    """
    tiles, room_w, room_h = observation_grid(obs)

    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    goals = {(x, y) for y in range(room_h - 1) for x in range(room_w - 1)
             if cell_open(tiles, room_w, room_h, x, y)
             and hostile_firing_action(obs, enemy, max_range,
                                       player_x=x * 8 - 2,
                                       player_y=y * 8 - 8)
             and (lane_ok is None or lane_ok(x * 8 - 2, y * 8 - 8))}
    def outside_cell(cell: tuple[int, int]) -> bool:
        return max(abs(enemy["x"] - (cell[0] * 8 - 2)),
                   abs(enemy["y"] - (cell[1] * 8 - 8))) >= min_reach

    if min_reach:
        outside = {cell for cell in goals if outside_cell(cell)}
        _route_outside["found"] = bool(outside)
        goals = outside or goals
    # #1548: after the retreat radius, which outranks it. Dropping loose
    # poses first could empty `outside` and bring back the #893 shuttle.
    goals = prefer_firm(obs, tiles, room_w, goals)
    if start in goals:
        # The caller owns the separate aim/fire beat once a real cardinal lane
        # exists. Do not walk out of it here. Goals are tested at the cell's
        # aligned pose, though, and the caller only calls this when the real
        # pose has no lane: off-grid by a few pixels, "hold" froze the pilot
        # for good (#720 follow-up). Step onto the aligned pose first.
        ax, ay = start[0] * 8 - 2, start[1] * 8 - 8
        if ((obs["x"], obs["y"]) != (ax, ay)
                and not (hostile_firing_action(obs, enemy, max_range)
                         and (lane_ok is None or lane_ok(obs["x"], obs["y"])))):
            step = axis_action(ax - obs["x"], ay - obs["y"])
            dx, dy = pad_delta(step)
            if pose_open(obs, obs["x"] + dx, obs["y"] + dy):
                return step
        return 0

    def plan(forbidden: frozenset) -> tuple[int, tuple[int, int] | None]:
        """The route's first beat and the cell it leads to (None: none)."""
        def allowed(cell: tuple[int, int]) -> bool:
            # #1599: `allow` is the caller's own keep-out (Briar's hedge).
            return cell not in forbidden and (allow is None or allow(cell))

        found = None
        if min_reach and _route_outside["found"]:
            # #1186: the shortest walk to a pose outside the retreat radius
            # can cut through it. The caller backs out of every step inside,
            # so the hero shuttled across the radius line for 600+ frames
            # without a swing (Wolfkin at (112,152) in stage-9 room 201,
            # three stacked Fold Stars below-left: left along the floor, then
            # up, where up first, then left, stays outside). Walk around the
            # radius when a route does; otherwise take the shortest one.
            found, parent = _bfs(tiles, room_w, room_h, start, goals,
                                 allow=lambda c: outside_cell(c) and allowed(c))
        if found is None:
            found, parent = _bfs(tiles, room_w, room_h, start, goals,
                                 allow=allowed if forbidden or allow else None)
        if found is None:
            # No reachable firing pose (#720). Holding the straight-line
            # direction pushed the hero into a wall forever. Walk to the
            # reachable pose nearest the target instead, and once there, step
            # toward it only where that step is actually open.
            found = min(parent, key=lambda c: abs(c[0] * 8 - 2 - enemy["x"])
                        + abs(c[1] * 8 - 8 - enemy["y"]))
            if found == start:
                step = axis_action(enemy["x"] - obs["x"], enemy["y"] - obs["y"])
                dx, dy = pad_delta(step)
                return (step if pose_open(obs, obs["x"] + dx, obs["y"] + dy)
                        else 0), None
        while parent[found] != start:
            found = parent[found]
        return grid_step_action(obs, start, found[0] - start[0],
                                found[1] - start[1]), found

    # #1630: the route plans from the start cell ((x + 2) >> 3) and knows no
    # Rune plates, so it can lead across a dark one. rune_guard turns that
    # step aside each beat and the next beat routes straight back: stage-4
    # room 82, Corvin, seed 0x9C1F0A37, shuttled x 68-71 for 2,300 frames
    # toward a Frost Lancer 150 px south through the phrase. As in rune_beat
    # (#1508), a step the guard refuses is a forbidden cell: route round it.
    forbidden: set[tuple[int, int]] = set()
    step, cell = plan(frozenset())
    for _ in range(4):
        if not step or cell is None or rune_guard(obs, step) == step:
            break
        forbidden.add(cell)
        retry, nxt = plan(frozenset(forbidden))
        if not retry:
            break
        step, cell = retry, nxt
    return step


BRIAR_BITE = 4           # px of a bud's cell a shot must cross
BRIAR_HEADINGS = (ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
                  ACTION_UP | ACTION_LEFT, ACTION_UP | ACTION_RIGHT,
                  ACTION_DOWN | ACTION_LEFT, ACTION_DOWN | ACTION_RIGHT)


def briar_lane(obs: dict, bud: tuple[int, int], reach: int,
               px: int, py: int) -> int:
    """#1724: the heading whose shot from (px, py) really reaches the bud.

    The cart tests one point, the shot's centre, against 8x8 cells
    (serpent_tail_blocks): the first live hedge cell under it takes the
    shot. hostile_firing_action accepts any overlap of the 7 px box with the
    bud and never sees the hedge, so "aimed" shots flew past the cell or died
    on the hedge before it. Walk the centre a pixel at a time: no other hedge
    cell, crown or wall first, and BRIAR_BITE px across the bud's cell, so a
    shot's stride cannot skip it."""
    tiles, room_w, room_h = observation_grid(obs)
    hedge = {((h["x0"] + 7) // 8, (h["y0"] + 7) // 8)
             for h in obs.get("hazards", []) if h["kind"] == "tail"}
    cell = (bud[0] // 8, bud[1] // 8)
    hood = next(((g["x"], g["y"]) for g in obs["hostiles"] if g.get("giant")),
                None)
    for pad in BRIAR_HEADINGS:
        dx, dy = pad_delta(pad)
        x, y = px + 5, py + 5        # born at +2, +2; the centre is 3 px in
        far = reach * 7 // 10 if dx and dy else reach
        # A cheap refusal: the bud must lie ahead on this heading.
        if ((dx and (bud[0] + 4 - x) * dx < -4) or (dy and (bud[1] + 4 - y) * dy < -4)
                or (not dx and x // 8 != cell[0]) or (not dy and y // 8 != cell[1])):
            continue
        bite = 0
        for _ in range(far):
            x, y = x + dx, y + dy
            at = (x // 8, y // 8)
            if at == cell:
                bite += 1
                if bite >= BRIAR_BITE:
                    return pad
                continue
            if (bite or at in hedge
                    or not (0 <= at[0] < room_w and 0 <= at[1] < room_h)
                    or tiles[at[1] * room_w + at[0]] not in SHOT_LANE_TILES
                    or not shot_inside_border(x + 1, y + 1, room_w, room_h)
                    or (hood and 0 <= x - hood[0] < 32 and 0 <= y - hood[1] < 24)):
                break
    return 0


def briar_lane_guards(obs: dict, bud: dict, reach: int):
    """#1599: a bud sits on Briar Crown's live hedge, and evade_filter keeps
    the hero out of the hedge's reach. A firing pose whose aim tap (pad + A,
    which also walks a pixel) steps into that reach lost its pad to
    evade_filter, and bare A fired along the old heading: 600+ frames into
    the east wall from the top-right corner (13 pos_stalls). A route along
    the hedge row was cancelled step by step the same way. ``lane_ok`` keeps
    firing poses whose pose and aim tap are both clear; ``clear`` keeps the
    walk to one off every hazard."""

    def lane_ok(px: int, py: int) -> bool:
        if hazard_score(obs, px, py):
            return False
        if obs.get("class_id") == 0:
            lane = hostile_firing_action(obs, bud, reach, player_x=px, player_y=py)
            dx, dy = pad_delta(lane)
            return not hazard_score(obs, px + dx, py + dy)
        lane = briar_lane(obs, (bud["x"], bud["y"]), reach, px, py)
        if not lane:
            return False
        dx, dy = pad_delta(lane)
        # The tap walks a pixel or two: still clear, and still on the bud.
        return (not hazard_score(obs, px + dx, py + dy)
                and bool(briar_lane(obs, (bud["x"], bud["y"]), reach,
                                    px + dx, py + dy)))

    def clear(cell: tuple[int, int]) -> bool:
        return not hazard_score(obs, cell[0] * 8 - 2, cell[1] * 8 - 8)

    return lane_ok, clear


def briar_action(obs: dict, enemy: dict, elapsed: int) -> int | None:
    """#1467: Briar Crown's shut crown is armour; a ripe bud on its hedge
    opens it, and a shot pops one only on its own 8x8 cell. A bud is a small,
    still target, not a body to orbit: turn and fire from a real lane, else
    walk to one (evade_filter keeps the hero off the live hedge). None (no
    lane, no route): fight the crown as before."""
    reach = FIRE_RANGES[obs["class_id"]]
    # #1724: every ripe bud, nearest first: the nearest may have no lane.
    buds = [{**enemy, "x": bx, "y": by, "hitbox": 0x88, "giant": False}
            for bx, by in enemy.get("briar_buds", [enemy["briar_target"]])]
    if obs["class_id"] == 0:
        # Wolfkin swings a blade (pad + A stabs, A alone is the weaker spin,
        # wolfkin_sword.c): the shot model below is not his weapon. With it he
        # won 5 of 24 instead of 12, so he keeps the loose lane and the tap.
        lane_ok, clear = briar_lane_guards(obs, buds[0], reach)
        lane = hostile_firing_action(obs, buds[0], reach)
        if lane and lane_ok(obs["x"], obs["y"]):
            return (lane | ACTION_A) if elapsed % 8 < 2 else ACTION_A
        step = route_to_hostile(obs, buds[0], reach, 16, lane_ok, clear)
        return hazard_aligned_step(obs, step) if step else None
    guards = [briar_lane_guards(obs, bud, reach) for bud in buds]
    for bud, (lane_ok, _) in zip(buds, guards):
        if lane_ok(obs["x"], obs["y"]):
            lane = briar_lane(obs, (bud["x"], bud["y"]), reach,
                              obs["x"], obs["y"])
            # Turn before firing: the aim tap came only on two beats in
            # eight, so the first shots left along the heading of the walk
            # (26 of 40 with a single-shot weapon, 2 of 33 now). Two frames
            # of pad, as a slow pass can miss one, with A up so no shot goes
            # the old way.
            if _taps["aim"] == lane and _taps["aim_held"] >= 2:
                return ACTION_A
            return lane
    for bud, (lane_ok, clear) in zip(buds, guards):
        step = route_to_hostile(obs, bud, reach, 16, lane_ok, clear)
        if step:
            return hazard_aligned_step(obs, step)
    return None


HAZARD_ALIGN_LOOK = 8


def hazard_aligned_step(obs: dict, step: int) -> int:
    """#1599: a BFS edge is checked from its cell's aligned pose, but the
    hero walks from wherever it stands. A step that runs into a hazard's
    reach within HAZARD_ALIGN_LOOK px is one evade_filter cancels: 7 px
    below the top row,
    LEFT along it brushed the hedge and the hero held still. Slide onto the
    start cell's aligned pose first, a pixel at a time, while that is
    clear."""
    dx, dy = pad_delta(step)
    # evade_filter judges the move 3 and 7 px out: look as far.
    if not any(hazard_score(obs, obs["x"] + dx * k, obs["y"] + dy * k)
               for k in range(1, HAZARD_ALIGN_LOOK + 1)):
        return step
    ax = (obs["x"] + 2) // 8 * 8 - 2
    ay = (obs["y"] + 8) // 8 * 8 - 8
    for pad in (axis_action(0, ay - obs["y"]) if ay != obs["y"] else 0,
                axis_action(ax - obs["x"], 0) if ax != obs["x"] else 0):
        if not pad:
            continue
        mx, my = pad_delta(pad)
        if (pose_open(obs, obs["x"] + mx, obs["y"] + my)
                and not hazard_score(obs, obs["x"] + mx, obs["y"] + my)):
            return pad
    return step


def route_to_pickup(obs: dict, pickup: dict) -> int:
    """Reach the walk-over pose for a visible Sigil without crossing cover."""
    tiles, room_w, room_h = observation_grid(obs)

    goals = set()
    for y in range(room_h - 1):
        for x in range(room_w - 1):
            px, py = x * 8 - 2, y * 8 - 8
            # Loot follows the complete visible 16x16 champion even though
            # terrain still uses the physically open feet/body pose.
            if (cell_open(tiles, room_w, room_h, x, y) and px + 16 > pickup["x"]
                    and px < pickup["x"] + 6
                    and py + 16 > pickup["y"]
                    and py < pickup["y"] + 6):
                goals.add((x, y))
    goals = prefer_firm(obs, tiles, room_w, goals)
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    if start in goals:
        target_x, target_y = start[0] * 8 - 2, start[1] * 8 - 8
        return axis_action(target_x - obs["x"], target_y - obs["y"])
    found, parent = _bfs(tiles, room_w, room_h, start, goals)
    if found is None:
        return axis_action(pickup["x"] - obs["x"], pickup["y"] - obs["y"])
    while parent[found] != start:
        found = parent[found]
    return grid_step_action(obs, start, found[0] - start[0], found[1] - start[1])


_b_release_beats = 0
_will_press = 0
_will_lane = 0
# #1619: every kit's hold-B ward (magic.c cast_ward). The cart casts on the
# B release after MAGIC_HOLD_FRAMES (24) held, and A during the hold is the
# A+B chord, which cancels it. WARD_COST is ward_cost[] by class.
MAGIC_HOLD_FRAMES = 24
WARD_HOLD = MAGIC_HOLD_FRAMES + 8     # passes, when the ROM has no _magic_hold
WARD_HOLD_GIVE_UP = 64    # the cart dropped the charge (a room change, a gap)
WARD_RETRY = 120          # passes after a release before the next hold
WARD_COST = (2, 2, 2, 5, 2)
SECONDARY_ITEMS = range(45, 49)       # Boomerang, Hookshot, Morningstar, Bombs
WARD_BLOCKED = (7, 15)    # QSTATUS_MUTE and QSTATUS_SEAL refuse every B cast
# Shot ETAs, in room passes (hostile shots move vx, vy a pass). A long ward
# starts on any shot on course within WARD_SOON. Shadow Veil's cast lands
# 25-29 passes into the hold and its 20+ i-frames run from there.
WARD_SOON = 60
VEIL_SOON = (MAGIC_HOLD_FRAMES + 8, MAGIC_HOLD_FRAMES + 24)
_ward = {"hold": 0, "release": 0, "at": None, "n": 0, "last": None}
# Per-class primary reach, shared by the pilot and the MAX trigger.
FIRE_RANGES = (36, 52, 96, 96, 52)
SAURAN_ROOM_RETREAT = int(os.environ.get("QUINTRA_SAURAN_ROOM_RETREAT", "24"))
SAURAN_ROOM_FIRE = int(os.environ.get("QUINTRA_SAURAN_ROOM_FIRE", "40"))
VESPINE_ROOM_RETREAT = int(os.environ.get("QUINTRA_VESPINE_ROOM_RETREAT", "24"))
VESPINE_ROOM_FIRE = int(os.environ.get("QUINTRA_VESPINE_ROOM_FIRE", "44"))


def _set_will(lane: int) -> None:
    global _will_press, _will_lane
    _will_press, _will_lane = 1, lane


def will_max_lane(obs: dict) -> int:
    """The lane to spend a banked Will level on a Colossus, or 0.

    Only with a real firing lane and nothing landing on the hero within
    8 frames of standing there (the release beat stands still)."""
    if not obs.get("will_level"):
        return 0
    giant = next((g for g in obs["hostiles"] if g.get("giant")), None)
    if giant is None:
        return 0
    # A shut body turns a MAX and keeps the level banked, so the beat repeated
    # every other frame, over the pilot's own dodge: into Bogheart's thump
    # (#1575), and up under Rimeweaver's jaws until he bit (#1823).
    if giant.get("shut"):
        return 0
    # #1628: on a Frost Wyrm icicle mark the step off comes first; the MAX
    # beat (Up + A at the head) outranked it and held the hero on the mark.
    cx, cy = obs["x"] + 8, obs["y"] + 12
    if any(h["kind"] == "icicle" and h["x0"] <= cx < h["x1"] and h["y0"] <= cy < h["y1"]
           for h in obs.get("hazards", ())):
        return 0
    lane = hostile_firing_action(obs, giant, FIRE_RANGES[obs["class_id"]])
    if not lane:
        return 0
    if _first_hit(obs, _path(obs, 0)[:8]) <= 8:
        return 0
    return lane

# #202: Colossus parts that are not entities (Serpent tail, Cinder
# Kilnbacks and floor brands) arrive as obs["hazards"] rectangles in
# hero-centre space. Moving parts get a wider berth than a painted pool;
# a pool still showing its warning ring counts once it is this close to
# igniting.
# A Fold Star cell (#263) hurts if any of the cartridge's five samples,
# centre +-3 px across and +-2 px down, lands on it: 3 covers both.
HAZARD_MARGIN = {"tail": 5, "kilnback": 6, "kiln_charge": 2, "brand": 2, "fold": 3, "limb": 2,
                 "fist": 3, "floor": 2,
                 # #1621: a Bramble Creep band bites the feet cell, and the
                 # band is already one cell wider than the cart's.
                 "thorn": 1,
                 # #1766: a player keeps about 5 px off the shut stone.
                 "harkstone": 5,
                 # #1828: the shut Rimeweaver, Bogheart and Sun Golem. The
                 # box is exact, and their open spots are hit from its edge.
                 "solid": 2,
                 # The bosses drawn as sprites: they move, so keep more off.
                 "body": 5,
                 # #1628: the obs box is the cart's own; 2 px of margin.
                 "icicle": 2,
                 # #1766: Bogheart's spore marks, likewise.
                 "spore": 2,
                 # #1905: a strand of his web, the box exact.
                 "root": 1,
                 # #1495: a fault lane and a thorn ring come exact from the
                 # env (the cart's own hit boxes in hero-centre space), so
                 # they need no margin.
                 "fault": 0, "thorn_bloom": 0,
                 # #1693: exact too, and 12 frames of the swing deep.
                 "pendulum": 0,
                 # The feet's own tile. The sink pulls at half walking speed,
                 # so its core is left early.
                 "wheel": 0, "sink": 6,
                 # #1630: an immortal Bubble or note crawler (bubble_hazard).
                 # Kept tight: two crawlers charging the hero along a column
                 # stall under the next note's plate (plates are walls to
                 # them), and a 6 px berth there covered the plate's trigger
                 # rows, so evasion held the hero above it for good (stage-7
                 # room 140, Vespine). Evasion re-reads it every frame.
                 "bubble": 2,
                 # #1672: a Basilisk lane, already the cart's exact cells
                 # (leybeam_hits_player) in hero-centre space.
                 "leybeam": 2}
HAZARD_WARN_FRAMES = 40
# #1495: a Fold Star's body hurts in both phases (combat.c's contact walk;
# the contracted core only differs in taking hits). In the stage 2-8 soak
# the hero closed 13-83 px of each fatal gap and the star 0-14: the pilot
# walked into slow or still stars, mostly expanded ones in 9-14-star
# courts, because evade_filter only knew shots, hazard cells and giants.
# The cart's test (aabb_overlap_player) puts the hero's 6x6 hurtbox at
# (x+5, y+9), so with the centre at (x+8, y+12) a touch is a centre within
# 3 px of the star's hitbox; FOLD_BODY_MARGIN keeps a step more than that.
FOLD_BODY_MARGIN = 3
# #1495: Charger bodies (Orc, Rope, Bog Toad, Frost Lancer: enemy_ai.c
# charger_tick). Lined up within 8 px of the hero's row or column, one
# holds still and blinks white with SFX_TICK for telegraph_ticks (14-34),
# then charges 2-3 px a tick down that fixed lane for up to 60 ticks.
# ai_data[2] is the mode (1 telegraph, 2 charge; obs "pattern") and
# ai_data[4] the dir8 heading (obs "collapse"). In the stage 2/6/7 soak
# every Orc hit came mid-charge after a 30+-frame wind-up, the hero still
# in the lane: evade_filter never read the tell. Now the lane ahead is a
# hazard, in hero-centre space, with the cart's contact box
# (aabb_overlap_player) plus CHARGE_LANE_MARGIN, but only as far as the
# body runs within CHARGE_LOOKAHEAD ticks, and only once the wind-up has
# CHARGE_WARN_TICKS left (ai_data[3], obs "ai_timer"). A hero leaves a lane
# in about 10 frames; dodging the whole 30-tick wind-up and the whole
# 120-px run kept heroes in Orc rooms from closing in at all (room changes
# 828 -> 788, pos_stall 22 -> 42 in the stage 2/6/7 sweep).
CHARGER_KINDS = frozenset({4, 9, 26, 28})
CHARGE_LOOKAHEAD = 20
CHARGE_WARN_TICKS = 12
CHARGE_LANE_MARGIN = 3
_DIR8 = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def charge_lane(g: dict):
    """The (x0, x1, y0, y1) open box of hero centres a winding-up or
    charging Charger can still reach, or None."""
    if g.get("kind") not in CHARGER_KINDS:
        return None
    mode, t = g.get("pattern"), g.get("ai_timer") or 0
    step = 3 if g["kind"] == 26 else 2       # Bog Toad's 120 charge_speed
    if mode == 1 and t <= CHARGE_WARN_TICKS:
        reach = max(0, CHARGE_LOOKAHEAD - t) * step
    elif mode == 2:
        reach = min(t, CHARGE_LOOKAHEAD) * step
    else:
        return None
    dx, dy = _DIR8[(g.get("collapse") or 0) & 7]
    hb = g.get("hitbox") or 0xFF
    m = 3 + CHARGE_LANE_MARGIN
    x0, x1 = g["x"] - m, g["x"] + (hb >> 4) + m
    y0, y1 = g["y"] - m, g["y"] + (hb & 15) + m
    if dx < 0:
        x0 -= reach
    elif dx > 0:
        x1 += reach
    if dy < 0:
        y0 -= reach
    elif dy > 0:
        y1 += reach
    return x0, x1, y0, y1


_PAD_STEP = {0: (0, 0), ACTION_UP: (0, -1), ACTION_RIGHT: (1, 0),
             ACTION_DOWN: (0, 1), ACTION_LEFT: (-1, 0)}


def pad_delta(action: int) -> tuple[int, int]:
    dx = dy = 0
    for bit in (ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT):
        if action & bit:
            dx += _PAD_STEP[bit][0]
            dy += _PAD_STEP[bit][1]
    return dx, dy


# sun_golem.h SG_SUNFALL_R: Sunfall strikes this far either way of its mark.
SUNFALL_R = int(re.search(r"#define SG_SUNFALL_R\s+(\d+)", (
    Path(__file__).resolve().parent.parent / "src/game/sun_golem.h").read_text())[1])

# Signature strike geometry, rebuilt from the charge's first frame exactly
# as colossus_signature.c's signature_arm records it: the hero's centre
# (x+8, y+12) and the cardinal direction from the boss centre (x+12, y+12).
_signature = {"armed": False, "dir": 0, "x": 0, "y": 0}


def track_signature(obs: dict) -> None:
    giant = next((g for g in obs["hostiles"] if g.get("giant")), None)
    if giant is None or not giant.get("charging"):
        _signature["armed"] = False
        return
    if _signature["armed"]:
        return
    # The cart aims as the charge starts. A simulated person notices later
    # (HumanFilter), but sees where it was aimed: "aimed" is both centres then.
    cx, cy, hx, hy = giant.get("aimed") or (
        giant["x"] + 12, giant["y"] + 12, obs["x"] + 8, obs["y"] + 12)
    dx, dy = hx - cx, hy - cy
    if abs(dx) >= abs(dy):
        direction = 2 if dx >= 0 else 6
    else:
        direction = 4 if dy >= 0 else 0
    _signature.update(armed=True, dir=direction, x=hx & 0xFF, y=hy & 0xFF)


def signature_danger(obs: dict, px: int, py: int, margin: int = 4) -> bool:
    """Would the pose (px, py) be inside the charging signature's strike?
    Mirrors signature_fire's per-stage test (pattern = stage index)."""
    if not _signature["armed"]:
        return False
    giant = next((g for g in obs["hostiles"] if g.get("giant")), None)
    if giant is None:
        return False
    stage = giant.get("pattern", 0)
    cx, cy = giant["x"] + 12, giant["y"] + 12
    hx, hy = px + 8, py + 12
    sx, sy, d = _signature["x"], _signature["y"], _signature["dir"]
    if stage in (0, 2, 7):
        width = (13 if stage == 0 else 19) + margin
        if d & 2:
            forward = hx >= cx - margin if d == 2 else hx <= cx + margin
            return forward and abs(hy - cy) < width
        forward = hy >= cy - margin if d == 4 else hy <= cy + margin
        return forward and abs(hx - cx) < width
    if stage == 1:
        return abs(hx - cx) < 76 + margin and abs(hy - cy) < 76 + margin
    if stage == 3:
        return abs(hx - cx) < 12 + margin or abs(hy - cy) < 12 + margin
    if stage == 4:
        return abs(hx - cx) < 64 + margin and abs(hy - cy) < 64 + margin
    if stage == 5:
        return abs(hy - sy) < 16 + margin
    if stage == 6:
        return max(abs(hx - sx), abs(hy - sy)) < SUNFALL_R + margin
    return abs(hx - cx) < 96 + margin and abs(hy - cy) < 96 + margin


# #1662: the Dread Reaper hunt (kind 34). Its 14x14 body deals contact
# damage in every phase, and the room stays sealed until it dies. The mGBA
# balance bot keeps four px off it (#881, reaper_body_away); this pilot had
# only #1495's detour yield, and walked into it. Stage-3 Corvin (room 56)
# lost all 8 HP to the body, three hits of four while it stood still.
ENEMY_STAGE_REAPER = 34
REAPER_BODY_MARGIN = 4      # px between the hurtbox and the body (#881)
# In stages 3, 6 and 9 the hunt Reaper charges (enemy_patterns.c
# enemy_return_variant, variant bosses_beaten % 3 == 2): a 32-frame tell
# (ai_data[2] 1) locks a cardinal, ai_data[4], then 24 frames of up to two
# 1-px steps a frame (ai_data[2] 2). The hero leaves the swept lane.
REAPER_CHARGE_REACH = 52    # 24 x 2 px, and a little
REAPER_LANE_MARGIN = 3
DIR8 = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def reaper_boxes(obs: dict) -> list[tuple[int, int, int, int, int]]:
    """(x0, y0, x1, y1, margin) contact boxes the hero keeps off: each live
    Reaper's body and, while a charge is told or under way, its lane."""
    boxes = []
    for g in obs.get("hostiles", ()):
        if g.get("kind") != ENEMY_STAGE_REAPER:
            continue
        hb = g.get("hitbox") or 0xEE
        x0, y0 = g["x"], g["y"]
        x1, y1 = x0 + (hb >> 4), y0 + (hb & 15)
        boxes.append((x0, y0, x1, y1, REAPER_BODY_MARGIN))
        # The variant is run_state.bosses_beaten % 3. obs["stage"] stops at
        # 9, but the post-win descent keeps counting bosses.
        bosses = obs.get("bosses", obs.get("stage", 1) - 1)
        if bosses % 3 == 2 and g.get("pattern") in (1, 2):
            dx, dy = DIR8[g.get("collapse", 0) & 7]
            r = REAPER_CHARGE_REACH
            boxes.append((min(x0, x0 + dx * r), min(y0, y0 + dy * r),
                          max(x1, x1 + dx * r), max(y1, y1 + dy * r),
                          REAPER_LANE_MARGIN))
    return boxes


def reaper_touch(obs: dict, px: int, py: int,
                 margin: int | None = None) -> bool:
    """The hero's hurtbox at (px, py), x+5..x+10 and y+9..y+14 (entity.c
    aabb_overlap_player), within a box's margin of a Reaper box."""
    for x0, y0, x1, y1, m in reaper_boxes(obs):
        m = m if margin is None else margin
        if (px + 11 + m > x0 and px + 5 - m < x1
                and py + 15 + m > y0 and py + 9 - m < y1):
            return True
    return False


def onto_reaper(obs: dict, pad: int, travel: int) -> bool:
    """#1662: does a `travel`-px lunge on `pad` carry the hurtbox into a
    Reaper's body or told charge lane? Already in one, only a lunge that
    ends in one counts: a dash out is the escape."""
    dx, dy = pad_delta(pad)
    px, py = obs["x"], obs["y"]
    if not (dx or dy):
        return False
    if reaper_touch(obs, px, py, margin=0):
        return reaper_touch(obs, px + dx * travel, py + dy * travel, margin=0)
    return any(reaper_touch(obs, px + dx * k, py + dy * k, margin=0)
               for k in range(1, travel + 1))


REAPER_ESCAPE_HORIZON = 48   # frames: leaving a lane can take 20 px
REAPER_STEP_LOOK = 4         # frames of a step checked for entering a box


def reaper_guard(obs: dict, action: int) -> int:
    """#1662: keep the hurtbox out of every Reaper box (reaper_boxes).

    Inside one, take the pad that leaves it soonest (evade_filter's 24-frame
    horizon is too short to leave a charge lane, so every pad tied and the
    routed retreat ran along it). Outside, drop a pad whose next poses enter
    one. A/B bits are kept, so a lined-up shot still fires. Neither pick
    walks into a shot evade_filter dodged: the variant-2 charge throws arcs
    at d+2 and d+6 every 8 frames, square across the sidestep."""
    if not any(g.get("kind") == ENEMY_STAGE_REAPER for g in obs["hostiles"]):
        return action
    px, py = obs["x"], obs["y"]
    pad = action & 0x0F

    def exit_frame(cand):
        if not cand:
            return REAPER_ESCAPE_HORIZON + 1
        for t, (x, y) in enumerate(_path(obs, cand, REAPER_ESCAPE_HORIZON), 1):
            if not reaper_touch(obs, x, y):
                return t
        return REAPER_ESCAPE_HORIZON + 1

    def shot_soon(cand):
        return _first_hit(obs, _path(obs, cand)) <= DASH_TRIGGER

    if reaper_touch(obs, px, py):
        exits = {c: exit_frame(c) for c in _CANDIDATES}
        best = min(_CANDIDATES, key=lambda c: (shot_soon(c), exits[c], c != pad))
        if exits[best] > REAPER_ESCAPE_HORIZON:
            return action
        return (action & ~0x0F) | best

    def enters(cand):
        return any(reaper_touch(obs, x, y)
                   for x, y in _path(obs, cand)[:REAPER_STEP_LOOK])

    if pad and enters(pad):
        for cand in [b for b in DIR_ACTIONS if pad & b] + [0]:
            if not (cand and enters(cand)) and not shot_soon(cand):
                return (action & ~0x0F) | cand
    return action


def hazard_score(obs: dict, px: int, py: int) -> int:
    """How many visible hazards (boss parts, room traps) the pose at (px, py) touches."""
    cx, cy = px + 8, py + 12
    hits = 2 if signature_danger(obs, px, py) else 0
    if reaper_touch(obs, px, py):
        hits += 1
    # A Colossus body is contact damage too: its 16px anchor sits inside a
    # roughly 36x24 contact box (large_boss_contact / the anchor hitbox).
    for g in obs["hostiles"]:
        # The Kiln King's anchor touches nobody (combat.c skips Ember's): its
        # body is the "kiln" hazard. This box reached 8 px further down and
        # held a hero beside the east wall still for minutes.
        if g.get("kiln_target"):
            continue
        if g.get("hexa_open"):
            continue            # #1818: a stunned head does not bite
        if g.get("giant") and (g["x"] - 6 <= cx < g["x"] + 34
                               and g["y"] - 2 <= cy < g["y"] + 30):
            hits += 1
        elif g.get("kind") == ENEMY_FOLD_STAR:
            hb = g.get("hitbox") or 0xFF
            m = 3 + FOLD_BODY_MARGIN
            if (g["x"] - m < cx < g["x"] + (hb >> 4) + m
                    and g["y"] - m < cy < g["y"] + (hb & 15) + m):
                hits += 1
        else:
            lane = charge_lane(g)
            if lane and lane[0] < cx < lane[1] and lane[2] < cy < lane[3]:
                hits += 1
    for h in obs.get("hazards", ()):
        if h["delay"] > HAZARD_WARN_FRAMES:
            continue
        m = HAZARD_MARGIN.get(h["kind"], 4)
        if h["x0"] - m <= cx < h["x1"] + m and h["y0"] - m <= cy < h["y1"] + m:
            hits += 1
    return hits


DASH_KEEP_OFF = frozenset({"hydra_head", "body", "solid", "harkstone", "tail"})


def dash_into_strike(obs: dict, bit: int) -> bool:
    """#1659: a dodge-dash along `bit` (DASH_TRAVEL px) would end in, or
    cross, a Hydra head's marked strike (its tell or lunge column). An aim
    tap re-pressed 8 frames after stepping out of a tell dashed the hero
    20 px back under the head for the bite. #1828: nor into a boss's body,
    where the dash's i-frames lapse (Duskharrow's robe)."""
    marks = [h for h in obs.get("hazards", ()) if h.get("kind") in DASH_KEEP_OFF]
    if not marks:
        return False
    dx, dy = pad_delta(bit)
    cx, cy = obs["x"] + 8, obs["y"] + 12
    for step in (8, 16, DASH_TRAVEL):
        x, y = cx + dx * step, cy + dy * step
        if any(h["x0"] <= x < h["x1"] and h["y0"] <= y < h["y1"] for h in marks):
            return True
    return False


def in_head_strike(obs: dict) -> bool:
    """The hero stands in a Hydra head's marked strike (tell, lunge or bite)."""
    cx, cy = obs["x"] + 8, obs["y"] + 12
    return any(h["kind"] == "hydra_head"
               and h["x0"] <= cx < h["x1"] and h["y0"] <= cy < h["y1"]
               for h in obs.get("hazards", ()))


# #1495: room traps (env _room_trap_cells). Never in a boss room. evade_filter
# breaks its ties by the frames a move spends in one of these; another
# floor hazard that should weigh the same is one more kind here (#1673).
ROOM_TRAP_KINDS = frozenset({"fault", "thorn_bloom", "pendulum", "wheel", "sink"})


def trap_exposure(obs: dict, poses: list[tuple[int, int]]) -> int:
    """Frames along `poses` inside a warned or hot room-trap box (#1495).

    judge samples three poses, so every way out of a fault lane scored
    alike and the routed pad won the tie: a route alternating LEFT (made
    UP) and DOWN shuttled Corvin mid-lane until the band came (stage 7
    court, seed 3). Counting every frame breaks the tie toward the shortest
    way out. Only room traps count, so Colossus fights are unchanged."""
    boxes = [h for h in obs.get("hazards", ())
             if h["kind"] in ROOM_TRAP_KINDS and h["delay"] <= HAZARD_WARN_FRAMES]
    if not boxes:
        return 0
    return sum(any(h["x0"] <= x + 8 < h["x1"] and h["y0"] <= y + 12 < h["y1"]
                   for h in boxes) for x, y in poses)


def hazard_depth(obs: dict, px: int, py: int) -> int:
    """How far the pose at (px, py) is inside the hazard rectangles that
    hold it: for each, the distance to its nearest edge (#1483).

    A Hexa slam marks a 5x5-cell square on the hero's feet and the tail a
    3-row band; from the middle no move leaves within EVADE_HORIZON frames,
    so every candidate scored the same and standing still won the tie,
    until the mark went hot under the hero. Depth breaks that tie toward
    the shortest way out."""
    cx, cy = px + 8, py + 12
    depth = 0
    for h in obs.get("hazards", ()):
        if h["delay"] > HAZARD_WARN_FRAMES:
            continue
        m = HAZARD_MARGIN.get(h["kind"], 4)
        x0, y0, x1, y1 = h["x0"] - m, h["y0"] - m, h["x1"] + m, h["y1"] + m
        if x0 <= cx < x1 and y0 <= cy < y1:
            depth += min(cx - x0 + 1, x1 - cx, cy - y0 + 1, y1 - cy)
    return depth


EVADE_HORIZON = 24          # frames a candidate move is simulated
EVADE_REACT = 24            # dodge any shot inside the horizon
HERO_SPEED = 1.0            # px/frame, measured 0.85-1.15 across classes
_CANDIDATES = (0, ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT,
               ACTION_UP | ACTION_RIGHT, ACTION_UP | ACTION_LEFT,
               ACTION_DOWN | ACTION_RIGHT, ACTION_DOWN | ACTION_LEFT)


def _path(obs: dict, pad: int,
          horizon: int = EVADE_HORIZON) -> list[tuple[int, int]]:
    """Hero poses for frames 1..horizon holding `pad`, stopping at
    walls (the same feet/body probes as routing)."""
    dx, dy = pad_delta(pad)
    # The hero, like every body, moves once per room-loop pass.
    scale = HERO_SPEED * _pace["rate"] * (0.75 if dx and dy else 1.0)
    px, py = obs["x"], obs["y"]
    poses, last = [], (px, py)
    for t in range(1, horizon + 1):
        nx = round(px + dx * scale * t)
        ny = round(py + dy * scale * t)
        if (nx, ny) != last and not pose_open(obs, nx, ny):
            nx, ny = last
            dx = dy = 0
            px, py = nx, ny
        poses.append((nx, ny))
        last = (nx, ny)
    return poses


# Room-loop passes per video frame, smoothed (1.0 in a light room). Projectiles move their public
# velocity once per pass, not once per frame; under load a pass takes 2-3
# frames, so per-frame extrapolation put every shot twice as far along.
_pace = {"rate": 1.0, "last": None}


def track_pace(obs: dict) -> None:
    counter = obs.get("loop_counter")
    if counter is None:
        return
    last = _pace["last"]
    _pace["last"] = counter
    if last is not None:
        step = (counter - last) & 0xFFFF
        if step <= 4:
            _pace["rate"] += (min(step, 1) - _pace["rate"]) * 0.05


def shot_box(shot: dict) -> tuple[int, int]:
    """The box the cart tests a shot with (entity_t.hitbox): a needle is 5x5,
    a bolt 4x4, an old boss wave or a kit sun 14x14 (#1693)."""
    return shot.get("w", 6), shot.get("h", 6)


def _first_hit(obs: dict, poses: list[tuple[int, int]]) -> int:
    """First frame a visible shot meets the 6x6 hurtbox (x+5, y+9) along
    `poses`, or EVADE_HORIZON + 1 if none does. Shots fly straight at
    their public velocity, each with its own box (shot_box) and a pixel or
    more of slack. A pearl is met, not dodged (pearl_guard)."""
    first = EVADE_HORIZON + 1
    for shot in obs["projectiles"]:
        if shot.get("pearl"):
            continue
        sx, sy, vx, vy = shot["x"], shot["y"], shot["vx"], shot["vy"]
        w, h = shot_box(shot)
        rate = _pace["rate"]
        for t, (hx, hy) in enumerate(poses, 1):
            if t >= first:
                break
            x, y = sx + vx * t * rate, sy + vy * t * rate
            # Wave and spiral shots wobble a pixel off their velocity now
            # and then; widen the box as the prediction ages.
            g = 1 + t // 6
            if (x + w + g > hx + 5 and x - g < hx + 11
                    and y + h + g > hy + 9 and y - g < hy + 15):
                first = t
                break
    return first


_evade = {"best_hit": EVADE_HORIZON + 1, "best_pad": 0, "still": 0}
# #976: frames evade_filter may hold the hero still against a routed move
# whose near future is clear (no shot on it, no hazard in its next
# EVADE_NEAR frames) before it lets the move through.
EVADE_FREEZE_FRAMES = 20
EVADE_NEAR = 4
_dash = {"seq": [], "ready_at": None}   # None: ready now

# #1494: a cleared room's loot. The pilot routed only to Sigils, so after
# every Colossus it walked out past the boss relic (PICKUP_ITEM) and its
# hearts, and it never drank a Riftwell: 15 of 30 runs that beat Briar
# Crown reached the next Riftwild without either and died there. A player
# takes both. The relic and hearts count only in the room where a giant
# was alive (its arena), hearts and a well only while they would heal, and
# each room gets LOOT_BUDGET beats so a drop the pilot cannot reach never
# holds it in place.
PICKUP_HEART_HALF, PICKUP_ITEM, PICKUP_RIFTWELL = 0, 3, 16
LOOT_BUDGET = 900
_loot = {"room": None, "giant_room": None, "giant": False, "spent": 0}


def loot_note(obs: dict) -> None:
    """Track the room and whether a giant is, or has been, alive in it.

    Read the raw hostiles, before controller_action hides a blinking Void
    Lord (#1253): while it is gone the fight is not over, and the first
    version of this rule sent the pilot after hearts mid-fight (stage-9
    boss deaths 3 -> 9 of 15)."""
    key = (obs.get("room"), obs.get("world_screen"), obs.get("world_mode"))
    if _loot["room"] != key:
        _loot["room"], _loot["spent"] = key, 0
    _loot["giant"] = any(enemy.get("giant") for enemy in obs["hostiles"])
    if _loot["giant"]:
        _loot["giant_room"] = key


def loot_target(obs: dict) -> dict | None:
    """The nearest loot worth a detour in a cleared room, or None."""
    if _loot["spent"] >= LOOT_BUDGET or _loot["giant"]:
        return None
    hurt = obs["hp"] < obs["hp_max"]
    arena = _loot["room"] == _loot["giant_room"]
    wanted = []
    for pickup in obs.get("pickups", []):
        kind = pickup["kind"]
        if arena and (kind == PICKUP_ITEM or (kind == PICKUP_HEART_HALF and hurt)):
            wanted.append(pickup)
        elif (kind == PICKUP_RIFTWELL and obs.get("world_mode")
              and (hurt or obs["mp"] < obs["mp_max"])):
            wanted.append(pickup)
    if not wanted:
        return None
    return min(wanted, key=lambda item: abs(item["x"] - obs["x"])
               + abs(item["y"] - obs["y"]))
# Pad press edges, for spotting an accidental dodge-dash double tap.
_taps = {"last_pad": 0, "press_at": {}, "aim": 0, "aim_held": 0}
DASH_TAP_WINDOW = 14       # room.c: room_tap_age <= 12 loop passes
# The same window in loop passes. Under load a pass takes 2-3 frames, so a
# 14-frame window let a re-press through that the cart still counted as the
# second tap (#807: stage 3 Corvin room 53, a RIGHT 15 frames after an
# A+RIGHT aim tap dashed out of the east door). The cart polls the pad once
# a pass and can see a 1-frame press a pass or two late, so the counter
# gap the pilot measures can run 2-3 over room_tap_age: a re-press 14
# passes on still dashed. 12 + 4 covers it.
DASH_TAP_PASSES = 16
DASH_TRAVEL = 24           # a dash lunges about 20 px
DASH_TRIGGER = 8            # dash when walking still meets a shot this soon
DASH_COOLDOWN_PASSES = 34   # room.c room_dash_cd 30, plus the taps


def reset_pilot() -> None:
    """Forget per-fight memory (a new state or room restarts elapsed at 0):
    the dash cooldown is a loop-counter mark and each save has its own."""
    global _b_release_beats, _will_press, _will_lane
    _b_release_beats = _will_press = _will_lane = 0
    _ward.update(hold=0, release=0, at=None, n=0, last=None)
    _signature.update(armed=False, dir=0, x=0, y=0)
    _pace.update(rate=1.0, last=None)
    _dash.update(seq=[], ready_at=None)
    _evade.update(best_hit=EVADE_HORIZON + 1, best_pad=0, still=0)
    _pearl["held"] = 0
    _fist["goal"] = None
    _solid_room["out"] = False
    _solid_wall["n"] = 0
    _talk.update(leaving=False, last_a=0)
    _blocked_doors.clear()
    _blocked_world_edges.clear()
    _world_arrival.update(screen=None, calls=0)
    _door_push.update(key=None, since=0)
    _taps.update(last_pad=0, press_at={}, aim=0, aim_held=0)
    _shunned.clear()
    _trips.clear()
    _held_target["key"] = None
    _corner.update(key=None, until=0)
    _still.clear()
    _outside_seen.clear()
    _doom.update(key=None, target=None)
    _dither.update(box=None, since=0, count=0, room=None, commit=0, pad=0,
                   last_pad=0, trail=[], detour=None, hp0={}, deferred=0)
    # #1495: keyed by room and the cart's loop counter, which every state
    # restarts near the same value, so a previous task's orbit side or Mirror
    # Moth plan in the same room carried into the next task on that qa_sweep
    # worker: Sauran's stage-4 court seed 3 stalled in room 66 in a 4-job
    # sweep and walked on through it when run alone.
    _orbit.clear()
    _mirror_seen.clear()
    _mirror_real.clear()
    # #1494's loot memory: a giant room from the last task must not make the
    # next task's room an arena.
    _loot.update(room=None, giant_room=None, giant=False, spent=0)
    pilot_puzzles.reset()


# #1152: dungeon trap pits (trap_hazards.c). Logical BG tile 5 drawn from
# VRAM bank 1; in the Riftwild that bank-1 slot is atlas art, so only
# dungeon rooms read it as a pit. The pilot routes round it as solid, but a
# dodge-dash is not stopped by it: the feet centre crossing one is a fall.
BGT_PIT = 5
DASH_REACH = 24               # px: the ~20 px lunge, with a margin
WAYGEAR_HOOK_BIT = 4          # player.waygear_owned bit 2: the Rift Hook


def crosses_pits(obs: dict) -> bool:
    """trap_hazards.h TRAP_HERO_CROSSES_PITS: Corvin (class 2), or a hero
    holding the Hook, crosses a trap pit with no fall (trap_pit_fall returns
    first), so the pit guards stand down for them. Routes still plan round
    pits (pose_open); only the guards that drop a harmless step do (#1462).
    In the Riftwild tile 5 is atlas art, never a pit, and the guards already
    skip it."""
    return (obs.get("class_id") == 2
            or bool(obs.get("waygear_owned", 0) & WAYGEAR_HOOK_BIT))


def dash_into_pit(obs: dict, pad: int) -> bool:
    """True when a dash on `pad` would carry the feet centre over a pit (a
    fall: never for a hero who crosses pits)."""
    if obs.get("world_mode") or crosses_pits(obs):
        return False
    tiles, room_w, room_h = observation_grid(obs)
    dx = (1 if pad & ACTION_RIGHT else 0) - (1 if pad & ACTION_LEFT else 0)
    dy = (1 if pad & ACTION_DOWN else 0) - (1 if pad & ACTION_UP else 0)
    fx, fy = obs["x"] + 8, obs["y"] + 12
    for step in range(1, DASH_REACH + 1):
        cx, cy = (fx + dx * step) // 8, (fy + dy * step) // 8
        if (0 <= cx < room_w and 0 <= cy < room_h
                and tiles[cy * room_w + cx] == BGT_PIT):
            return True
    return False


def dash_macro(obs: dict, pad: int) -> None:
    """Queue the dodge-dash double tap (room.c: two presses of one axis
    within 12 loop passes; 14 i-frames and a ~20 px lunge). Each tap is
    held 2 frames so a 2-frame loop pass still sees the edge."""
    cardinal = next((b for b in (ACTION_UP, ACTION_RIGHT, ACTION_DOWN,
                                 ACTION_LEFT) if pad & b), 0)
    if not cardinal:
        return
    _dash["seq"] = [pad, pad, 0, 0, pad, pad]
    _dash["ready_at"] = obs.get("loop_counter", 0) + DASH_COOLDOWN_PASSES


# #1853: who answers a fresh A press (pickup.c pickup_nearby_speaker): the
# town residents and the Wayfarer, up to 20 px away on both axes. The cart
# lets a hero at the edge of that box fire with its back turned; the pilot
# treats the whole box as talking range.
SPEAKERS = frozenset({7, 8, 9, 10, 12, 15, 17, 18, 21})
PICKUP_SHOP = 4
WARE_STANCE = 12           # at a shop's ware, A buys: nobody answers
TALK_REACH = 20
TALK_CLEAR = TALK_REACH + 4    # a press lands a pass or two late: 4 px of walking
TALK_ARM = TALK_CLEAR + 10     # start holding A this far out in a fight
_talk = {"leaving": False, "last_a": 0}


def talk_gap(obs: dict, x: int, y: int) -> int:
    """Px from pose (x, y) to the nearest speaker, on the longer axis."""
    pickups = obs.get("pickups") or ()
    if any(p["kind"] == PICKUP_SHOP
           and max(abs(p["x"] - x), abs(p["y"] - y)) <= WARE_STANCE for p in pickups):
        return 255
    return min((max(abs(p["x"] - x), abs(p["y"] - y))
                for p in pickups if p["kind"] in SPEAKERS), default=255)


def a_is_down(obs: dict) -> bool:
    """A is held and the cart has read it: holding on is no fresh press."""
    return bool(_talk["last_a"] and obs.get("input_keys", ACTION_A) & ACTION_A)


def leave_talk_step(obs: dict) -> int:
    """The first step of the shortest walk out of talking range, or 0."""
    straight = []
    for pad in DIR_ACTIONS:
        dx, dy = pad_delta(pad)
        x, y = obs["x"], obs["y"]
        for n in range(1, 2 * TALK_CLEAR + 2):
            x, y = x + dx, y + dy
            if not pose_open(obs, x, y):
                break
            if talk_gap(obs, x, y) > TALK_CLEAR:
                if not steps_out_door(obs, pad, n + 2):
                    straight.append((n, pad))
                break
    if straight:
        return min(straight)[1]
    tiles, room_w, room_h = observation_grid(obs)
    goals = {(x, y) for y in range(room_h - 1) for x in range(room_w - 1)
             if cell_open(tiles, room_w, room_h, x, y)
             and talk_gap(obs, x * 8 - 2, y * 8 - 8) > TALK_CLEAR}
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    found, parent = _bfs(tiles, room_w, room_h, start, goals - {start})
    if found is None:
        return 0
    while parent[found] != start:
        found = parent[found]
    return grid_step_action(obs, start, found[0] - start[0], found[1] - start[1])


def talk_guard(obs: dict, action: int) -> int:
    """#1853: fight beside a speaker without talking to it.

    Only a fresh A press talks; A held from outside goes on firing. A firing
    pose beside a Wayfarer opened the dialog, dialog_action closed it with A
    up, and the next shot opened it again: 66 talks in 3,000 frames with the
    target untouched. Do what a player does: step out, press A there, and
    come back in with it held."""
    if not obs["hostiles"]:
        _talk["leaving"] = False
        return action
    gap = talk_gap(obs, obs["x"], obs["y"])
    if gap > TALK_ARM:
        _talk["leaving"] = False
        return action
    if a_is_down(obs):
        _talk["leaving"] = False
    elif gap <= TALK_CLEAR and action & ACTION_A:
        _talk["leaving"] = True
    if _talk["leaving"]:
        if gap > TALK_CLEAR:
            return ACTION_A            # out: stand until the cart reads the press
        step = leave_talk_step(obs)
        if step:
            return step
        _talk["leaving"] = False       # walled in with it
        return action
    # B's own beats need A up (the A+B chord); evade and dashes keep their pads.
    if gap > TALK_CLEAR or a_is_down(obs):
        if not action & ACTION_B:
            action |= ACTION_A
    return action


def talk_mute(obs: dict, action: int) -> int:
    """#1853: the last word on A: no fresh press inside talking range."""
    if (action & ACTION_A and not a_is_down(obs)
            and talk_gap(obs, obs["x"], obs["y"]) <= TALK_REACH
            and not (obs.get("puzzle") or {}).get("locked")):
        action &= ~ACTION_A
    return action


def leech_shed_pad(obs: dict) -> int:
    """#1675: the dash that shakes off a latched Gloam Leech, or 0.

    The Leech rides the hero and drains 1 HP every 45 passes, and only the
    i-frames of a dodge-dash release it (enemy_ai.c leech_tick). It sits
    inside every weapon's reach, so the pilot stood at a wall under one for
    900 frames, down to 1 HP. The i-frames come with the launch, so a dash
    that a wall cuts short still works; take the longest open lunge that
    ends far from the other bodies and never one into a hazard, a pit, a
    door or a dark Rune plate."""
    if not any(enemy.get("latched") for enemy in obs["hostiles"]):
        return 0
    if (_dash["ready_at"] is not None
            and ((obs.get("loop_counter", 0) - _dash["ready_at"]) & 0xFFFF) >= 0x8000):
        return 0
    others = [enemy for enemy in obs["hostiles"] if not enemy.get("latched")]
    best, best_key = 0, None
    for pad in (ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT):
        if (steps_out_door(obs, pad, DASH_EXIT_MARGIN) or dash_into_pit(obs, pad)
                or dash_onto_rune(obs, pad)
                or dash_into_strike(obs, pad) or onto_reaper(obs, pad, DASH_REACH)
                or onto_thorn(obs, pad, DASH_TRAVEL + 4)
                or onto_kiln(obs, pad, DASH_TRAVEL + 4)
                or onto_hydra_coil(obs, pad, DASH_TRAVEL + 4)
                or onto_fading_plate(obs, pad, DASH_TRAVEL + 4)):
            continue
        dx, dy = pad_delta(pad)
        x, y = obs["x"], obs["y"]
        run = 0
        while run < DASH_TRAVEL and pose_open(obs, x + dx, y + dy):
            x, y, run = x + dx, y + dy, run + 1
        gap = min((max(abs(o["x"] - x), abs(o["y"] - y)) for o in others), default=99)
        key = (hazard_score(obs, x, y), gap < 20, -run, -gap)
        if best_key is None or key < best_key:
            best, best_key = pad, key
    return best


def evade_filter(obs: dict, action: int) -> int:
    """Keep the chosen move unless a visible shot or boss-part hazard is
    on it; then take the pad direction that stays clear longest (#202).

    Every candidate (eight ways or standing) is walked EVADE_HORIZON
    frames against each shot's straight flight and the hazard rectangles.
    The original direction wins ties, so routing and attacking carry on;
    the A/B bits are kept, so a sidestep may still fire.
    """
    if (not obs["projectiles"] and not obs.get("hazards")
            and not any(g.get("giant") or g.get("kind") in (
                ENEMY_FOLD_STAR, ENEMY_STAGE_REAPER) or charge_lane(g)
                for g in obs["hostiles"])):
        return action
    pad = action & 0x0F
    if pad and action & ACTION_A:
        # An aim tap (pad + A) sets the firing heading and moves a pixel or
        # two: keep it unless a shot lands within 3 frames or the very next
        # pose is in a hazard. Replacing it left the stored aim stale, so
        # every following neutral-A shot flew past the boss.
        poses = _path(obs, pad)
        if (_first_hit(obs, poses[:3]) > 3
                and not hazard_score(obs, *poses[1])):
            return action
        # A solid body there and no shot near: make room for the next tap.
        if (onto_solid_body(obs, pad) and _first_hit(obs, poses[:8]) > 8
                and not hazard_score(obs, obs["x"], obs["y"])):
            back = make_room(obs, pad)
            if back:
                return (action & ~(ACTION_A | 0x0F)) | back

    depth: dict[int, int] = {}

    def judge(cand: int) -> tuple:
        poses = _path(obs, cand)
        hit = _first_hit(obs, poses)
        haz = sum(hazard_score(obs, x, y)
                  for x, y in (poses[3], poses[7], poses[-1]))
        away = 0
        void = next((g for g in obs["hostiles"] if void_charging(g)), None)
        if void is not None and not _signature["armed"]:
            # #1253: World Collapse charging. Among equally safe pads, keep to
            # the announced corner: a shot dodge along the top wall carried
            # Corvin from the corner to 42 px out for the blast.
            sx, sy = VOID_SAFE[void.get("safe_slot", 0) & 3]
            ex, ey = poses[-1]
            away = abs(ex - sx) + abs(ey - sy)
        if _signature["armed"]:
            # A wide strike (Coil Tempest, Miasma Bloom, Event Horizon) is
            # only left by distance: prefer the move that gains the most.
            giant = next((g for g in obs["hostiles"] if g.get("giant")), None)
            if giant is not None:
                ex, ey = poses[-1]
                away = -max(abs(ex + 8 - giant["x"] - 12),
                            abs(ey + 12 - giant["y"] - 12))
        depth[cand] = hazard_depth(obs, *poses[-1])
        return (-min(hit, EVADE_HORIZON + 1), haz, away, trap_exposure(obs, poses))

    base = judge(pad)
    _evade["best_hit"] = -base[0]
    # React late: a hero clears a 6px hurtbox in ~8 frames, so a shot more
    # than EVADE_REACT frames out leaves time to keep firing first.
    if base[0] < -EVADE_REACT and base[1] == 0 and not hazard_score(
            obs, obs["x"], obs["y"]):
        return action
    best, best_key = pad, base + (0,)
    keys = {pad: best_key}
    for cand in _CANDIDATES:
        if cand == pad:
            continue
        key = keys[cand] = judge(cand) + (1,)
        if key < best_key:
            best, best_key = cand, key
    here = hazard_depth(obs, obs["x"], obs["y"])
    if best == 0 and here:
        # #1483: standing on warned or hot ground only won a tie because no
        # move leaves it within the horizon (a Hexa slam on the hero's
        # feet). Among the moves as safe as standing, take the one that
        # ends nearest an edge, so the hero walks out before it burns.
        out = min((c for c, k in keys.items() if c and k[:2] == best_key[:2]
                   and depth[c] < here), key=lambda c: (depth[c], keys[c]), default=0)
        if out:
            best, best_key = out, keys[out]
    _evade["best_hit"] = -best_key[0]
    _evade["best_pad"] = best
    # #976: standing still wins every tie, so a hazard far along every route
    # (Fold Star bloom tendrils 7-24 frames out, or a walk whose 24th frame
    # touches a Colossus) froze the hero for 1,000+ frames. Standing is a
    # dodge only when it beats the route on shots or on the near future. If
    # no shot meets the route and its next EVADE_NEAR poses are clear, the
    # routed move goes through after EVADE_FREEZE_FRAMES held. It is judged
    # again every frame, so it stops as soon as the hazard is near.
    # #1828: a wall of a body stays where it is, and off_shut_body stops the
    # hero at its edge: it is near only within that guard's own step. With the
    # evasion margin on top, Wolfkin stood for good a pixel short of its firing
    # pose at the Sun Golem.
    loose = {**obs, "hazards": [h for h in obs.get("hazards", ())
                                if h["kind"] != "solid"]}
    if (best == 0 and pad and -base[0] > EVADE_HORIZON
            and not hazard_score(obs, obs["x"], obs["y"])
            and not onto_solid_body(obs, pad)
            and not any(hazard_score(loose, x, y)
                        for x, y in _path(obs, pad)[:EVADE_NEAR])):
        _evade["still"] += 1
        if _evade["still"] > EVADE_FREEZE_FRAMES:
            _evade["best_pad"] = pad
            return action
    else:
        _evade["still"] = 0
    if best == 0 and pad and onto_solid_body(obs, pad):
        _solid_wall["n"] += 1
    return (action & ~0x0F) | best


def dialog_action(elapsed: int) -> int:
    """Close an open dialog: release, A, release, B in 4-frame beats.

    Same cadence as the mGBA bot (#765). dialog_enter paints for about 7
    frames without polling, so a short pulse can land inside it, and a
    button already held from the room shows no new edge. Releases between
    presses make every A and B a fresh edge, and the cycle repeats for as
    long as the dialog stays open.
    """
    beat = elapsed % 16
    if beat < 4 or 8 <= beat < 12:
        return 0
    return ACTION_A if beat < 8 else ACTION_B


# #893: an immortal Bubble (ENEMY_BUBBLE with ai_data[2] ==
# ENEMY_AUX_BUBBLE_IMMORTAL, entity.h) rejects every hit and never blocks the
# room's clear (room.c). observe() exposes ai_data[2] as "pattern".
ENEMY_BUBBLE = 44
BUBBLE_IMMORTAL = 0xB7


def is_clear_hazard(enemy: dict) -> bool:
    return enemy.get("kind") == ENEMY_BUBBLE and enemy.get("pattern") == BUBBLE_IMMORTAL


def bubble_hazard(enemy: dict) -> dict:
    """#1630: an immortal Bubble's body as an obs["hazards"] rectangle.

    #893 hides it from the fight (no hit lands), but its contact still costs
    a heart, and a note crawler's also locks A (#316). Hidden, nothing in the
    pilot steered round it: freed from a 2-px rune shuttle in stage-4 room
    82, Corvin walked across the phrase into the crawler three times and
    died. The cart's touch is its 6x6 body (hitbox 0x66 at x, y) on the
    hero's 6x6 hurtbox at (x+5, y+9), so in hero-centre space (x+8, y+12)
    a touch is ex-2 <= cx <= ex+8 (and the same in y). The rectangle is that
    span with 1 px spare on the left/top edge; HAZARD_MARGIN adds the rest."""
    x, y = enemy["x"], enemy["y"]
    return {"kind": "bubble", "x0": x - 3, "y0": y - 3, "x1": x + 9, "y1": y + 9,
            "delay": 0}


def is_vanished(obs: dict, enemy: dict) -> bool:
    """A body the cart hid on purpose: inside the real camera view, yet
    without EF_ON_SCREEN.

    The camera-sector refresh flags every body within 15 px of any camera
    position in its 16 px sector (entity_visibility.c), so an in-view body
    lacking the flag cleared it itself: a hiding Vault Hand or a blinked
    Shade or Veil Magus, parked at the (80, 200) limbo point. It takes no
    hits, and holding a firing pose on it froze Corvin for 600+ frames in
    the stage-8 court (room 163, #940).
    """
    if enemy.get("on_screen", True):
        return False
    cam_x, cam_y = obs.get("camera_x", 0), obs.get("camera_y", 0)
    return (cam_x <= enemy["x"] < cam_x + VIEW_W
            and cam_y <= enemy["y"] < cam_y + VIEW_H)


# Confusion's d-pad remaps (status_kind.c remap_dirs), pressed -> moved:
# 0 quarter turn clockwise, 1 horizontal mirror, 2 half turn, 3 axes swap.
_CONFUSION_REMAP = (
    {0x01: 0x02, 0x02: 0x04, 0x04: 0x08, 0x08: 0x01},
    {0x01: 0x01, 0x04: 0x04, 0x08: 0x02, 0x02: 0x08},
    {0x01: 0x04, 0x04: 0x01, 0x08: 0x02, 0x02: 0x08},
    {0x01: 0x08, 0x08: 0x01, 0x04: 0x02, 0x02: 0x04},
)
STATUS_SLOW = 3        # QSTATUS_SLOW
STATUS_CONFUSION = 6   # QSTATUS_CONFUSION


def confusion_premap(obs: dict, action: int) -> int:
    """Press the bits the cart's Confusion remap turns into ``action``.

    The HUD reads CONFUS and a player learns the turn in a step. The pilot
    planned in world directions, so a mirrored d-pad walked it straight
    into the wall it meant to leave: Sauran held RIGHT for 600+ frames on
    Riftwild screen 16, moving left into a hedge (#940).
    """
    if obs.get("status_kind") != STATUS_CONFUSION or not action & 0x0F:
        return action
    remap = _CONFUSION_REMAP[obs.get("confusion_mode", 0) & 3]
    pad = 0
    for pressed, moved in remap.items():
        if action & moved:
            pad |= pressed
    return (action & ~0x0F) | pad


RUNE_LOOKAHEAD = 4


def _rune_cell(px: int, py: int) -> tuple:
    """The cart's plate-contact cell for a pose (puzzle_update_player)."""
    return ((px + 8) >> 3, (py + 12) >> 3)


def rune_guard(obs: dict, action: int) -> int:
    """#1178: never step onto a dark Rune plate that is not the next note.

    A pad step whose contact cell would be a trap (pilot_puzzles.
    rune_trap_cells) turns into the first perpendicular step that keeps off
    every trap, or into no step; A and B are kept. Standing on a trap
    already (knocked there) is left alone: stepping off costs nothing."""
    pad = action & 0x0F
    if not pad:
        return action
    traps = pilot_puzzles.rune_trap_cells(obs)
    if not traps:
        return action
    px, py = obs["x"], obs["y"]
    here = _rune_cell(px, py)

    def lands_on_trap(step: int) -> bool:
        # Input lag and walking speed carry a released step a few pixels
        # on, so look RUNE_LOOKAHEAD px along it, not one.
        dx, dy = pad_delta(step)
        for k in range(1, RUNE_LOOKAHEAD + 1):
            cell = _rune_cell(px + dx * k, py + dy * k)
            if cell != here and cell in traps:
                return True
        return False

    if not lands_on_trap(pad):
        return action
    if pad & (ACTION_LEFT | ACTION_RIGHT):
        sides = (ACTION_UP, ACTION_DOWN)
    else:
        sides = (ACTION_LEFT, ACTION_RIGHT)
    for side in sides:
        dx, dy = pad_delta(side)
        if not lands_on_trap(side) and pose_open(obs, px + dx, py + dy):
            return (action & ~0x0F) | side
    return action & ~0x0F


def dash_onto_rune(obs: dict, pad: int) -> bool:
    """#1688: a dash on `pad` would carry the feet across a dark Rune plate
    that is not the next note. Two route taps in 12 passes lunged Corvin
    over one in room 118, from 17 px out: past RUNE_LOOKAHEAD."""
    traps = pilot_puzzles.rune_trap_cells(obs)
    if not traps:
        return False
    dx, dy = pad_delta(pad)
    here = _rune_cell(obs["x"], obs["y"])
    cells = {_rune_cell(obs["x"] + dx * k, obs["y"] + dy * k)
             for k in range(1, DASH_REACH + 1)}
    return bool((cells - {here}) & traps)


PIT_LOOKAHEAD = 4


DUSK_SKIN = 5             # ai_data[2] of Duskharrow (src/game/duskharrow.h)
GOLEM_SKIN = 6


def dusk_linked(obs: dict) -> bool:
    """#1582: Duskharrow's Soul Link holds (the HUD shows the link icon)."""
    dusk = obs.get("dusk")
    return bool(dusk and dusk.get("link")) and any(
        h.get("giant") and h.get("pattern") == DUSK_SKIN for h in obs["hostiles"])


# #1788: the Claw Sword in hero space (wolfkin_sword.c): a stab is 8 px boxes
# from the body's edge (4 on a cardinal heading, 3 on a diagonal, 6 px apart),
# a spin 10 px boxes on all eight headings out to 28 px.
LINK_BLADE_SLACK = 5       # px the hero and the reaper may move in a swing


def blade_boxes(x: int, y: int, pad: int) -> list[tuple[int, int, int, int]]:
    """(x0, y0, x1, y1) of every blade segment for A with `pad` held."""
    dx, dy = pad_delta(pad)
    if dx or dy:
        n, step = (3, 6) if dx and dy else (4, 8)
        bx = x + (16 if dx > 0 else -8 if dx < 0 else 4)
        by = y + (16 if dy > 0 else -8 if dy < 0 else 4)
        return [(bx + dx * step * k, by + dy * step * k,
                 bx + dx * step * k + 8, by + dy * step * k + 8) for k in range(n)]
    out = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for off in ((8, 14, 20) if dx and dy else (12, 20, 28) if dx or dy else ()):
                bx, by = x + 3 + dx * off, y + 3 + dy * off
                out.append((bx, by, bx + 10, by + 10))
    return out


def blade_on_reaper(obs: dict, x: int, y: int, pad: int) -> bool:
    """#1788: would Wolfkin's blade from (x, y) touch the reaper's 40x24 hit
    box (combat.c boss_box_test)? Its wisps circle 28 px from its middle:
    level with it they are inside that box, above and below it they are not."""
    m = LINK_BLADE_SLACK
    boxes = blade_boxes(x, y, pad)
    return any(x1 > g["x"] - 4 - m and x0 < g["x"] + 36 + m
               and y1 > g["y"] + 4 - m and y0 < g["y"] + 28 + m
               for g in obs["hostiles"] if g.get("giant") for x0, y0, x1, y1 in boxes)


LINK_SWING = 24            # ticks before the link to stop swinging and back off
LINK_STAND_OFF = 40        # px kept from the linked reaper's hit box


def reaper_gap(obs: dict, x: int, y: int) -> int:
    """Px from the hero's middle at pose (x, y) to the reaper's hit box."""
    cx, cy = x + 8, y + 12
    return min((max(g["x"] - 4 - cx, cx - g["x"] - 36, g["y"] + 4 - cy, cy - g["y"] - 28)
                for g in obs["hostiles"] if g.get("giant")), default=255)


def linked_blade_action(obs: dict) -> int:
    """#1788: Wolfkin while the Soul Link holds, and from the late part of
    its LINK warning on the HUD. A stab at a wisp only from a pose whose
    blade misses the reaper (above or below it); else stand off and wait, as
    a player does: the link holds 96 ticks in 256. The distance matters as
    much as the blade: his Flame Ward (3 s) sears any body it circles into,
    and a swing already out when the link comes on is turned back too."""
    for wisp in sorted((h for h in obs["hostiles"] if not h.get("giant")),
                       key=lambda h: abs(h["x"] - obs["x"]) + abs(h["y"] - obs["y"])):
        lane = hostile_firing_action(obs, wisp, FIRE_RANGES[0])
        if lane and not blade_on_reaper(obs, obs["x"], obs["y"], lane):
            return lane | ACTION_A
    if reaper_gap(obs, obs["x"], obs["y"]) >= LINK_STAND_OFF:
        return 0
    return max(_CANDIDATES, key=lambda pad: reaper_gap(obs, *_path(obs, pad)[7]))


def link_stand_off(obs: dict) -> int:
    """The other four heroes while the Soul Link holds: off the reaper, and
    wait. The HUD warns LINK, then says NO ATK, and a dotted tether joins him
    to the hero. #1793 taught only Wolfkin to leave; the rest held fire where
    they stood, 11-15 px from his robe, and took his bullets there for a
    quarter of the fight. With one change, no other: skilled Vespine 4 -> 15
    wins of 16, Corvin 0 -> 10, Picsean 4 -> 11."""
    if reaper_gap(obs, obs["x"], obs["y"]) >= LINK_STAND_OFF:
        return 0
    return max(_CANDIDATES, key=lambda pad: reaper_gap(obs, *_path(obs, pad)[7]))


HUNT_GAP = 24              # px from the reaper's hit box a 96 px weapon keeps
HUNT_STEP = 6              # a step back must open this much in 8 frames


def hunt_back_off(obs: dict) -> int:
    """Corvin and Picsean in the hunt: their shots cross the room, but the
    lane rule below fires from wherever a lane is open, about 12 px from the
    robe, too near to see a bullet and step aside. A pad away from him while
    he is inside HUNT_GAP; 0 when far enough, or cornered (then fight)."""
    here = reaper_gap(obs, obs["x"], obs["y"])
    if here >= HUNT_GAP:
        return 0
    def after(pad):
        return reaper_gap(obs, *_path(obs, pad)[7])
    best = max(_CANDIDATES, key=after)
    return best if after(best) >= here + HUNT_STEP else 0


def dusk_link_soon(obs: dict) -> bool:
    """The HUD's LINK warning has run long enough that a swing begun now
    (up to 21 ticks) would still be out when the link comes on."""
    dusk = obs.get("dusk")
    return bool(dusk and dusk.get("link_in", 255) <= LINK_SWING)


def link_guard(obs: dict, action: int) -> int:
    """#1582: no attack while the Soul Link holds and only the reaper is left
    to hit: a player who sees the link holds fire and keeps moving. With a
    wisp alive the pilot targets it (pick_target) and fires on; #1788: but
    Wolfkin's blade passes through a wisp, so he holds a swing that would
    reach the reaper too. B is kept: held, it is the ward, and the barriers
    dodge with it."""
    if not action & ACTION_A or not dusk_linked(obs):
        return action
    if any(not h.get("giant") for h in obs["hostiles"]) and not (
            obs["class_id"] == 0
            and blade_on_reaper(obs, obs["x"], obs["y"], action & 0x0F)):
        return action
    return action & ~ACTION_A


FIST_SEARCH = 36           # px around the hero to look for a way out
FIST_BODY_COST = 8         # a way out that points at the body must save this much
FIST_AHEAD = (3, 6, 9)     # px ahead that must not lead back under a fist
_fist = {"goal": None}


WELL_REACH, WELL_NEAR = 28, 20       # dusk_voids.h DV_PULL_R, DV_PULL_NEAR
WELL_BERTH = 16                      # px from its middle: the rim bites at 11
WELL_AHEAD = 12                      # frames looked ahead


def well_guard(obs: dict, action: int) -> int:
    """#1967: lean against a black hole that draws the hero in.

    It pulls anyone within 28 px, and every lane between two holes lies within 24,
    so nobody stands clear of them all: a person feels the drift and steers against
    it. Here: when the way pressed, with the pull, ends in the rim within WELL_AHEAD
    frames, the nearest other pad that does not. A and B are kept."""
    wells = obs.get("void_wells")
    if not wells:
        return action
    px, py = obs["x"], obs["y"]
    spd = obs.get("spd", 5) / 5

    def reach(x, y):
        return min((max(abs(x - w[0]), abs(y - w[1])), w) for w in wells)

    def closest(pad):
        """(least, last) distance to a hole on that way."""
        dx, dy = pad_delta(pad)
        if pad and not pose_open(obs, px + dx * 4, py + dy * 4):
            dx = dy = 0
        x, y, least = px + 8.0, py + 12.0, 99
        for _ in range(WELL_AHEAD):
            d, w = reach(x, y)
            least = min(least, d)
            pull = 0 if d > WELL_REACH else spd * (5 / 8 if d <= WELL_NEAR else 5 / 14)
            x += dx * spd + pull * ((w[0] > x) - (w[0] < x))
            y += dy * spd + pull * ((w[1] > y) - (w[1] < y))
        return least, reach(x, y)[0]

    pad = action & 0x0F
    now, well = reach(px + 8, py + 12)
    if now > WELL_REACH + WELL_AHEAD or closest(pad)[0] >= WELL_BERTH:
        return action
    want = pad_delta(pad)
    pads = [a | b for a in (0, ACTION_LEFT, ACTION_RIGHT) for b in (0, ACTION_UP, ACTION_DOWN)]

    def rate(p):
        least, last = closest(p)
        dx, dy = pad_delta(p)
        safe = least >= min(WELL_BERTH, now)
        return (not safe, -last if not safe else 0, abs(dx - want[0]) + abs(dy - want[1]), -last)

    best = min((p for p in pads if not p or not onto_floor_patch(obs, p)), key=rate, default=pad)
    return action & ~0x0F | best


def fist_guard(obs: dict, action: int) -> int:
    """#1823: out from under a Sun Golem fist by one way, chosen once.

    A player who sees the fist hang over them picks the near side and goes. The
    pilot's layers each picked their own way: the route went back toward the
    body while evade_filter left by the other side, flipping every few frames
    until the fist landed, and grid_guard cancelled any step over a warned
    square, so the hero waited under the fist on a safe one. Here: the pose
    soonest reached outside every fist's box, off the grid's squares and the
    floor's patches, kept until the hero stands there. Outside the boxes, no
    step back in. A and B are kept.

    A Blood Hydra bite is the same: a marked box, the whole tell to walk out of
    it. In 76 of 162 bites that landed, the hero had flipped between two ways
    out, or stood still: evade_filter's way crossed a Blood Rain pool or the
    coil, and the guards after it cancelled each step."""
    fists = [h for h in obs.get("hazards", ())
             if h["kind"] in ("fist", "hydra_head") and h["delay"] <= HAZARD_WARN_FRAMES]
    if not fists:
        _fist["goal"] = None
        return action
    px, py = obs["x"], obs["y"]
    par = (obs.get("sun_grid") or {}).get("par")
    keep_off = [h for h in obs["hazards"] if h["kind"] in ("floor", "solid")]

    body = [h for h in keep_off if h["kind"] == "solid"]

    def within(boxes, x, y, m):
        return any(h["x0"] - m <= x < h["x1"] + m and h["y0"] - m <= y < h["y1"] + m
                   for h in boxes)

    patches = obs.get("floor_patches") or ()

    def pooled(x, y):
        cx, cy = (x + 8) >> 3, (y + 12) >> 3
        return any(tx <= cx < tx + w and ty <= cy < ty + h
                   for tx, ty, w, h, _k in patches)

    def barred(x, y):
        """A step the guards after this one cancel."""
        return pooled(x, y) and not pooled(px, py) or on_hydra_coil(obs, x, y)

    def clear_way(dx, dy):
        """The walk there, as it is pressed: the diagonal first."""
        ux, uy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        return not any(barred(px + ux * min(k, abs(dx)), py + uy * min(k, abs(dy)))
                       for k in range(3, max(abs(dx), abs(dy)) + 3, 3))

    def good(gx, gy):
        cx, cy = gx + 8, gy + 12
        if pooled(gx, gy) or on_hydra_coil(obs, gx, gy):
            return False
        return (not within(fists, cx, cy, 1) and not within(keep_off, cx, cy, 0)
                and not (par is not None and sun_grid_burns(cx >> 3, cy >> 3, par))
                and pose_open(obs, gx, gy))

    if not within(fists, px + 8, py + 12, 1):
        _fist["goal"] = None
        pad = action & 0x0F
        for side in (pad, pad & (ACTION_LEFT | ACTION_RIGHT),
                     pad & (ACTION_UP | ACTION_DOWN)):
            dx, dy = pad_delta(side)
            if side and not any(within(fists, px + 8 + dx * k, py + 12 + dy * k, 1)
                                for k in FIST_AHEAD):
                return (action & ~0x0F) | side
        return action & ~0x0F
    goal = _fist["goal"]
    if goal is None or not good(*goal) or not clear_way(goal[0] - px, goal[1] - py):
        best = None
        for dy in range(-FIST_SEARCH, FIST_SEARCH + 1, 2):
            for dx in range(-FIST_SEARCH, FIST_SEARCH + 1, 2):
                a, b = sorted((abs(dx), abs(dy)))
                cost = a / 0.75 + b - a        # a diagonal pixel is slower
                # Not toward the shut body: controller_action drops a second
                # tap whose dash would reach it.
                ux, uy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
                if within(body, px + 8 + ux * DASH_REACH, py + 12 + uy * DASH_REACH, 0):
                    cost += FIST_BODY_COST
                if (best is None or cost < best[0]) and good(px + dx, py + dy) \
                        and pose_open(obs, px + dx // 2, py + dy // 2) \
                        and clear_way(dx, dy):
                    best = (cost, (px + dx, py + dy))
        if best is None:
            return action
        goal = _fist["goal"] = best[1]
    gx, gy = goal
    pad = (ACTION_RIGHT if gx > px else ACTION_LEFT if gx < px else 0) \
        | (ACTION_DOWN if gy > py else ACTION_UP if gy < py else 0)
    return (action & ~0x0F) | pad


# #1766: the pearl (bullet_bat.c). A press swings for 8 passes and rests 20;
# a pearl within 14 px of the hero's centre on both axes (20 on Easy) goes back.
PEARL_REACH, PEARL_REACH_EASY = 14, 20
PEARL_READY = 36           # stop firing this far out, so the press is an edge
_pearl = {"held": 0}


def pearl_guard(obs: dict, action: int) -> int:
    """Bat a pearl that is coming in: let A go as it nears, then press once it
    is in reach. A player reads its size and flash; the pilot its position."""
    reach = PEARL_REACH_EASY if obs.get("difficulty") == 1 else PEARL_REACH
    near = None
    for s in obs["projectiles"]:
        if not s.get("pearl"):
            continue
        dx, dy = s["x"] - obs["x"], s["y"] - obs["y"] - 4
        d = max(abs(dx), abs(dy))
        if dx * s["vx"] + dy * s["vy"] < 0 and (near is None or d < near):
            near = d
    if near is not None and near <= PEARL_READY:
        action &= ~(ACTION_A | ACTION_B)
        if near <= reach + 2 and not _pearl["held"]:
            action |= ACTION_A
    _pearl["held"] = action & ACTION_A
    return action


def harvest_guard(obs: dict, action: int) -> int:
    """#1582: in Duskharrow's Harvest omen, walk the feet onto the lantern
    path (the Doom Strike's safe rectangles) and hold there.

    A player reads the darkened room, the lit lanterns and the DOOM on the
    HUD, and walks to the nearest light. The pilot does that and no more: it
    does not fire (the Soul Link holds through the omen, so shots on the
    reaper come back), and it does not try the link reversal (taking two
    hits on purpose), which is left to skilled players."""
    dusk = obs.get("dusk")
    if not dusk or dusk.get("mode") != 2 or not dusk.get("rects"):
        return action
    fx, fy = obs["x"] + 8, obs["y"] + 12
    best = None
    for tx, ty, w, h in dusk["rects"]:
        # The nearest point of the rectangle, a few px inside its edge.
        gx = min(max(fx, tx * 8 + 4), (tx + w) * 8 - 4)
        gy = min(max(fy, ty * 8 + 4), (ty + h) * 8 - 4)
        d = abs(gx - fx) + abs(gy - fy)
        if best is None or d < best[0]:
            best = (d, gx, gy)
    _, gx, gy = best
    pad = 0
    if gx > fx + 1:
        pad |= ACTION_RIGHT
    elif gx < fx - 1:
        pad |= ACTION_LEFT
    if gy > fy + 1:
        pad |= ACTION_DOWN
    elif gy < fy - 1:
        pad |= ACTION_UP
    return pad


def sun_grid_burns(cx: int, cy: int, par: int) -> bool:
    """#1583: a cell the Solar Grid's current cast burns (sun_golem.c)."""
    return 1 <= cx <= 26 and 2 <= cy <= 14 and ((cx >> 2) + (cy >> 2) + par) & 1 == 1


def grid_guard(obs: dict, action: int) -> int:
    """#1583: off the Sun Golem's warned squares before they burn.

    A player sees the cracked sunlit squares of the Solar Grid and steps onto
    a plain one. With the feet on a warned or burning square, the pad heads
    for the nearest square of the other parity that the hero can stand on;
    A and B are kept (the pilot fires on while it moves)."""
    grid = obs.get("sun_grid")
    if not grid:
        return action
    fx, fy = obs["x"] + 8, obs["y"] + 12
    par = grid["par"]
    if not sun_grid_burns(fx >> 3, fy >> 3, par):
        # Off the warned squares: no step onto one (a few px ahead), as
        # pit_guard keeps the feet off a pit.
        pad = action & 0x0F
        if not pad:
            return action
        dx, dy = pad_delta(pad)
        if not any(sun_grid_burns((fx + dx * k) >> 3, (fy + dy * k) >> 3, par)
                   for k in (2, 4, 6)):
            return action
        for side in (pad & (ACTION_LEFT | ACTION_RIGHT), pad & (ACTION_UP | ACTION_DOWN)):
            if not side:
                continue
            sx, sy = pad_delta(side)
            if not any(sun_grid_burns((fx + sx * k) >> 3, (fy + sy * k) >> 3, par)
                       for k in (2, 4, 6)):
                return (action & ~0x0F) | side
        return action & ~0x0F
    best = None
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            cx, cy = (fx >> 3) + dx, (fy >> 3) + dy
            if sun_grid_burns(cx, cy, par) or not (1 <= cx <= 26 and 2 <= cy <= 14):
                continue
            gx, gy = cx * 8 + 4, cy * 8 + 4
            if not pose_open(obs, gx - 8, gy - 12):
                continue
            d = abs(gx - fx) + abs(gy - fy)
            if best is None or d < best[0]:
                best = (d, gx, gy)
    if best is None:
        return action
    _, gx, gy = best
    pad = 0
    if gx > fx + 1:
        pad |= ACTION_RIGHT
    elif gx < fx - 1:
        pad |= ACTION_LEFT
    if gy > fy + 1:
        pad |= ACTION_DOWN
    elif gy < fy - 1:
        pad |= ACTION_UP
    return (action & ~0x0F) | pad


def pit_guard(obs: dict, action: int) -> int:
    """#1152: never walk the feet centre onto a trap pit.

    Routes keep a pose's four foot corners off pits (pose_open), but an
    evade, unstick or attack step does not go through pose_open, and a pit
    is a fall from any HP. On one stack build the stage-6 Vespine entry
    pilot walked down onto room 125's pit beside a Void Bat at full hearts
    (#1397). As rune_guard: a pad step whose feet centre would reach a pit
    within PIT_LOOKAHEAD px turns into the first perpendicular step that
    keeps off it, or into no step; A and B are kept. Already over a pit
    (knocked there), the step is left alone.

    #1462: no guard for a hero who crosses pits (crosses_pits). Corvin over
    two side-by-side pits in stage-5 room 90 had its route's step LEFT,
    across the other pit, dropped here every frame (neither side step was an
    open pose): no input for 3,000 frames."""
    pad = action & 0x0F
    if not pad or obs.get("world_mode") or crosses_pits(obs):
        return action
    tiles, room_w, room_h = observation_grid(obs)
    px, py = obs["x"], obs["y"]
    here = _rune_cell(px, py)

    def lands_in_pit(step: int) -> bool:
        dx, dy = pad_delta(step)
        for k in range(1, PIT_LOOKAHEAD + 1):
            cx, cy = _rune_cell(px + dx * k, py + dy * k)
            if ((cx, cy) != here and 0 <= cx < room_w and 0 <= cy < room_h
                    and tiles[cy * room_w + cx] == BGT_PIT):
                return True
        return False

    if not lands_in_pit(pad):
        return action
    if pad & (ACTION_LEFT | ACTION_RIGHT):
        sides = (ACTION_UP, ACTION_DOWN)
    else:
        sides = (ACTION_LEFT, ACTION_RIGHT)
    for side in sides:
        dx, dy = pad_delta(side)
        if not lands_in_pit(side) and pose_open(obs, px + dx, py + dy):
            return (action & ~0x0F) | side
    return action & ~0x0F


UNSTICK_MAX = 16


def unstick_step(obs: dict) -> int:
    """#1178: a step toward the nearest legal pose when the hero stands in an
    illegal one, or 0.

    Knocked to a pose whose feet overlap spikes while room.c's hazard point
    stays on plain floor, the hero's own cell reads as solid to every route
    search (move_walkable admits hazards only under the hazard point), so
    _controller_action held no input for 2,000 frames among 13 bodies
    (stage-5 room 87, Normal Wolfkin). Only that case moves: a legal pose,
    or a fight that steps anyway, is left alone. The pad heads for the
    nearest legal pose within UNSTICK_MAX px along the eight pad headings.
    Admitting hazards for the whole route instead (any foot corner on one)
    walked heroes across the Sun Lattice's spike fields: 19 pos_stalls vs
    10 over stage 4-5 entry and Riftwild states."""
    px, py = obs["x"], obs["y"]
    if pose_open(obs, px, py):
        return 0
    headings = (ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
                ACTION_UP | ACTION_LEFT, ACTION_UP | ACTION_RIGHT,
                ACTION_DOWN | ACTION_LEFT, ACTION_DOWN | ACTION_RIGHT)
    for dist in range(1, UNSTICK_MAX + 1):
        for step in headings:
            dx, dy = pad_delta(step)
            if pose_open(obs, px + dx * dist, py + dy * dist):
                return step
    return 0


# #1621: the Doom Strike (boss_doom.c). Through the omen every other goal
# waits: the pilot walks to a safe cell, then stands on the deepest one it can
# reach in time (a cell on a safe rectangle's edge can sit inside a part's
# contact reach, #1622) and fires from there without moving. The target is
# chosen once an omen and kept: re-choosing every beat flipped between two
# equally deep cells and the re-presses became a dodge-dash off the shelter.
# The slowest hero walks 0.8 px a frame; DOOM_ARRIVE_SPARE frames are kept
# for the last alignment and a slip.
DOOM_PX_PER_FRAME = 0.8
DOOM_ARRIVE_SPARE = 16
_doom = {"key": None, "target": None}


def _doom_pose(cell: tuple[int, int]) -> tuple[int, int]:
    return cell[0] * 8 - 2, cell[1] * 8 - 8


def doom_feet_cell(obs: dict) -> tuple[int, int]:
    """boss_doom.c hero_tx / hero_ty: the cart works in u8."""
    return ((obs["x"] + 8) & 0xFF) >> 3, ((obs["y"] + 12) & 0xFF) >> 3


def doom_grid(obs: dict) -> tuple[list[int], int, int]:
    """The pilot's grid plus a standing huge boss's statue box as wall: the
    cart refuses any pose whose feet meet it (GOLEM_STATUE_BOX), and a route
    under Harkstone's stone pressed into it for the whole omen."""
    tiles, room_w, room_h = observation_grid(obs)
    box = obs.get("statue_box")
    if box:
        tiles = list(tiles)
        bx, by, bw, bh = box
        for cy in range(by, min(by + bh, room_h)):
            for cx in range(bx, min(bx + bw, room_w)):
                tiles[cy * room_w + cx] = STATUE_WALL_AS
    return tiles, room_w, room_h


def doom_safe_cells(obs: dict, grid=None, clear=None) -> dict:
    """Open cells of the omen's safe rectangles -> (hazard free, depth):
    depth is the cell's distance in from its rectangle's nearest edge."""
    doom = obs.get("doom")
    if not doom:
        return {}
    tiles, room_w, room_h = grid or doom_grid(obs)
    clear = clear or _hazard_free(obs)
    cells = {}
    for tx, ty, rw, rh in doom["rects"]:
        for y in range(ty, ty + rh):
            for x in range(tx, tx + rw):
                if 0 < x < room_w - 1 and 0 < y < room_h - 1 \
                        and cell_open(tiles, room_w, room_h, x, y):
                    depth = min(x - tx, tx + rw - 1 - x, y - ty, ty + rh - 1 - y)
                    best = cells.get((x, y), (False, -1))
                    cells[(x, y)] = max(best, (clear((x, y)), depth))
    return cells


def _hazard_free(obs: dict):
    """cell -> no visible part at its grid pose, memoised for one beat."""
    memo = {}

    def free(cell):
        if cell not in memo:
            memo[cell] = not hazard_score(obs, *_doom_pose(cell))
        return memo[cell]
    return free


def _doom_walk(grid, cells, start, free):
    tiles, room_w, room_h = grid
    dist, parent, queue = {start: 0}, {start: None}, [start]
    for cur in queue:
        x, y = cur
        for nxt in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            if (nxt not in parent and cell_open(tiles, room_w, room_h, *nxt)
                    and (free is None or nxt in cells or free(nxt))):
                parent[nxt] = cur
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist, parent


def doom_action(obs: dict) -> int | None:
    """The pad for this beat of a Doom Strike omen, or None when no omen is
    live. 0 means stand (the feet are on the chosen safe cell)."""
    doom = obs.get("doom")
    if not doom:
        _doom.update(key=None, target=None)
        return None
    grid = doom_grid(obs)
    free = _hazard_free(obs)
    cells = doom_safe_cells(obs, grid, free)
    if not cells:
        _doom.update(key=None, target=None)
        return None
    _, room_w, room_h = grid
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    # Round the parts on the way when there is a way round.
    dist, parent = _doom_walk(grid, cells, start, free)
    if not any(c in dist for c in cells):
        dist, parent = _doom_walk(grid, cells, start, None)
    reach = [c for c in cells if c in dist]
    if not reach:
        return None
    budget = max(0, doom["left"] - DOOM_ARRIVE_SPARE) * DOOM_PX_PER_FRAME
    key = (doom["length"], tuple(doom["rects"]))
    target = _doom["target"] if _doom["key"] == key else None
    if target not in reach or (dist[target] * 8 > budget
                               and doom_feet_cell(obs) != target):
        # A new omen, or the kept cell is out of time now (a knock-back, a
        # dropped re-press): the deepest cell in reach, else the nearest.
        in_time = [c for c in reach if dist[c] * 8 <= budget] or \
            [min(reach, key=lambda c: (dist[c], c))]
        target = max(in_time, key=lambda c: (cells[c], -dist[c], c))
        _doom.update(key=key, target=target)
    if doom_feet_cell(obs) == target:
        return 0
    # #1581: Slow leaves a speed-4 hero only 60 walking pixels before
    # Absolute Zero. The far corner is 72 px by the cardinal route. Walk
    # both axes together where the entire rectangle to shelter is clear.
    # Stop each axis by the feet the strike checks. The route grid can
    # enter the target up to 6 px before the feet do when walking left.
    if (obs.get("status_kind") == STATUS_SLOW
            and any(h.get("wyrm_target") for h in obs["hostiles"])):
        x0, x1 = sorted((start[0], target[0]))
        y0, y1 = sorted((start[1], target[1]))
        if all((x, y) in dist and free((x, y))
               for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)):
            fx, fy = doom_feet_cell(obs)
            dx, dy = target[0] - fx, target[1] - fy
            return (axis_action(dx, 0) if dx else 0) | (axis_action(0, dy) if dy else 0)
    if start == target:
        px, py = _doom_pose(target)
        return axis_action(px - obs["x"], py - obs["y"])
    step = target
    while parent[step] != start:
        step = parent[step]
    return grid_step_action(obs, start, step[0] - start[0], step[1] - start[1])


# #1621: Briar Crown's Bramble Creep bands (obs["hazards"] kind "thorn",
# already one cell wider than the cart's). A band bites the feet cell, so it
# is a floor rule like the Kiln's body: once one is warned within
# HAZARD_WARN_FRAMES the pilot walks out the shortest way, and outside one no
# pad bit may carry the feet into it. The generic evade only breaks ties, and
# in a corner band every candidate tied while the fight walked the hero in.
def thorn_boxes(obs: dict) -> list[tuple[int, int, int, int]]:
    """Warned or live bands as feet-cell boxes (x0, y0, x1, y1), half-open."""
    return [(h["x0"] // 8, h["y0"] // 8, h["x1"] // 8, h["y1"] // 8)
            for h in obs.get("hazards", ())
            if h["kind"] == "thorn" and h["delay"] <= HAZARD_WARN_FRAMES]


def _in_thorn(boxes, cell) -> bool:
    return any(x0 <= cell[0] < x1 and y0 <= cell[1] < y1 for x0, y0, x1, y1 in boxes)


def thorn_escape(obs: dict) -> int | None:
    """The pad out of a band under the feet, else None."""
    boxes = thorn_boxes(obs)
    if not boxes or not _in_thorn(boxes, doom_feet_cell(obs)):
        return None
    tiles, room_w, room_h = doom_grid(obs)
    start = (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
             max(0, min(room_h - 2, (obs["y"] + 8) // 8)))
    goals = {(x, y) for y in range(1, room_h - 1) for x in range(1, room_w - 1)
             if not _in_thorn(boxes, (x, y))}
    found, parent = _bfs(tiles, room_w, room_h, start, goals)
    if found is None:
        return None
    if found == start:
        px, py = _doom_pose(found)
        return axis_action(px - obs["x"], py - obs["y"])
    while parent[found] != start:
        found = parent[found]
    return grid_step_action(obs, start, found[0] - start[0], found[1] - start[1])


def onto_thorn(obs: dict, pad: int, travel: int = 4) -> bool:
    """Would `pad` carry the feet from outside every band into one within
    `travel` px? Already inside, thorn_escape steers."""
    boxes = thorn_boxes(obs)
    if not boxes or _in_thorn(boxes, doom_feet_cell(obs)):
        return False
    dx, dy = pad_delta(pad)
    return any(_in_thorn(boxes, doom_feet_cell({"x": obs["x"] + dx * k,
                                                 "y": obs["y"] + dy * k}))
               for k in range(1, travel + 1))


def controller_action(obs: dict, elapsed: int) -> int:
    """Pilot beat plus press-edge bookkeeping (see _pilot_action).

    The pilot re-presses a direction often (aim taps between route steps).
    Twice within the cartridge's tap window is a dodge-dash, and a ~20 px
    lunge from up to DASH_TRAVEL px out carried the hero through the entry
    door mid-fight (balance_rooms, stage 3 Corvin). Drop that re-press while
    hostiles are alive, or when it would lunge over a trap pit (#1152);
    dashes queued by dash_macro are deliberate and kept.
    """
    loot_note(obs)
    if any(is_clear_hazard(enemy) for enemy in obs["hostiles"]):
        # #893: the nearest-target fight chased an immortal Bubble for 4000+
        # frames in the stage 3/4 courts (rooms 44 and 67) while a killable
        # Bomber waited, and the mid-fight door guards then held the hero
        # inside a cleared room. It is no fight: hide it from the pilot.
        # #1630: its contact still hurts (and a note crawler's locks A), so
        # evasion still sees it, as a hazard rectangle (bubble_hazard).
        obs = {**obs,
               "hostiles": [enemy for enemy in obs["hostiles"]
                            if not is_clear_hazard(enemy)],
               "hazards": list(obs.get("hazards") or ())
               + [bubble_hazard(enemy) for enemy in obs["hostiles"]
                  if is_clear_hazard(enemy)]}
    if any(is_vanished(obs, enemy) for enemy in obs["hostiles"]):
        # #1253: not a Void Lord charging World Collapse. Its blink can
        # leave EF_ON_SCREEN clear in full view (#1255) and the body goes
        # undrawn, but the corner still flickers and ticks: a player runs.
        obs = {**obs, "hostiles": [enemy for enemy in obs["hostiles"]
                                   if not is_vanished(obs, enemy)
                                   or void_charging(enemy)]}
    gates = passable_gates(obs.get("class_id", -1), obs.get("waygear_owned", 0))
    _move["walkable"] = move_walkable(obs, gates)
    deliberate = bool(_dash["seq"]) if elapsed else False
    action = _pilot_action(obs, elapsed)
    # #1621: only in a room (a dialog beat is the pilot's A pulse).
    in_room = obs.get("screen", SCREEN_ROOM) != SCREEN_DIALOG
    doom = doom_action(obs) if in_room else None
    if doom is not None:
        # The omen outranks every goal. On the safe cell keep firing (A/B)
        # without a pad bit; on the way there, only walk. A queued dodge
        # (dash_macro, evade) would lunge past a 3x3 shelter: drop it.
        action = doom if doom else action & (ACTION_A | ACTION_B)
        _dash["seq"] = []
        deliberate = False
    elif in_room:
        thorn = thorn_escape(obs)
        if thorn:
            action = thorn | (action & ACTION_B)
        else:
            # Pad + A is Wolfkin's stab, a lunge of ~14 px (an aim tap for
            # the other kits): look as far as a dash reaches then.
            stab = action & ACTION_A and obs.get("class_id") == 0
            reach = DASH_REACH if stab else 4
            for bit in DIR_ACTIONS:
                if action & bit and onto_thorn(obs, bit, reach):
                    action &= ~bit
            if action & 0x0F and onto_thorn(obs, action & 0x0F, reach):
                action &= ~0x0F
    escape = (fading_escape(obs, _move["walkable"]) or hydra_coil_escape(obs)
              or floor_patch_escape(obs, _move["walkable"]))
    if escape:
        action = (action & ~0x0F) | escape
    else:
        # Off a live plate, keep off it: drop any pad bit (alone, or as
        # part of a diagonal) whose next few px land the feet on one.
        for bit in DIR_ACTIONS:
            if action & bit and onto_fading_plate(obs, bit):
                action &= ~bit
        if action & 0x0F and onto_fading_plate(obs, action & 0x0F):
            action &= ~0x0F
        # Nor onto a boss's burning floor. Wolfkin's stab lunges (above).
        reach = DASH_REACH if action & ACTION_A and obs.get("class_id") == 0 else 4
        for bit in DIR_ACTIONS:
            if action & bit and onto_floor_patch(obs, bit, reach):
                action &= ~bit
        if action & 0x0F and onto_floor_patch(obs, action & 0x0F, reach):
            action &= ~0x0F
        # #1480: never step into the Kiln King's hot brick. The planner's
        # walls are its cells, but an aim tap, a route step toward a door
        # with no lane-legal pose (a short reach) or a fallback chase can
        # still press into the body.
        for bit in DIR_ACTIONS:
            if action & bit and onto_kiln(obs, bit):
                action &= ~bit
        if action & 0x0F and onto_kiln(obs, action & 0x0F):
            action &= ~0x0F
        # #1828: nor into any other body that costs a heart.
        action = off_shut_body(obs, action)
        # Nor sideways or up into the Hydra's coil. With no pad left, go
        # down: the coil hangs from the top wall and the floor is below it.
        coil = [bit for bit in DIR_ACTIONS
                if action & bit and onto_hydra_coil(obs, bit)]
        for bit in coil:
            action &= ~bit
        if action & 0x0F and onto_hydra_coil(obs, action & 0x0F):
            coil.append(action & 0x0F)
            action &= ~0x0F
        if (coil and not action & 0x0F and not onto_hydra_coil(obs, ACTION_DOWN)
                and not onto_floor_patch(obs, ACTION_DOWN)):
            action |= ACTION_DOWN
    if in_room and doom is None:
        action = bog_web_step(obs, action)    # #1905: no layer walks onto a root
    deliberate = deliberate or bool(_dash["seq"])
    pad = action & 0x0F
    counter = obs.get("loop_counter")
    for bit in DIR_ACTIONS:
        if not pad & bit or _taps["last_pad"] & bit:
            continue
        last = _taps["press_at"].get(bit)
        if last is None:
            recent = False
        elif last[1] is not None and counter is not None:
            recent = ((counter - last[1]) & 0xFFFF) <= DASH_TAP_PASSES
        else:
            recent = elapsed - last[0] <= DASH_TAP_WINDOW
        # #1152: the same re-press beside a trap pit lunges over its lip
        # (the lunge is not stopped there the way a wall stops it): a fall.
        if (not deliberate and recent
                and ((obs["hostiles"] and steps_out_door(
                        obs, bit, DOOR_EXIT_MARGIN + DASH_TRAVEL))
                     or dash_into_pit(obs, bit)
                     or dash_onto_rune(obs, bit)
                     or onto_kiln(obs, bit, DASH_TRAVEL + 4)
                     # #1621: a lunge carries the hero off the shelter, or
                     # into a thorn band.
                     or doom is not None
                     or onto_thorn(obs, bit, DASH_TRAVEL + 4)
                     # #1659: an aim tap re-pressed in the Hydra's tell
                     # dashed the hero back into the strike's column. Inside
                     # the column already, the press is the way out: dropping
                     # it held the hero under the head until the bite.
                     or (dash_into_strike(obs, bit) and not in_head_strike(obs))
                     # #1662: an aim tap's double tap lunged into a resting
                     # Reaper's body.
                     or onto_reaper(obs, bit, DASH_TRAVEL + 4)
                     or onto_reaper(obs, pad, DASH_TRAVEL + 4))):
            action &= ~bit
            if obs.get("world_mode") and not action & 0x0F:
                # #883: on a field the same drop pinned the hero beside an
                # exit for good (a stationary enemy's firing pose lay past
                # it). Field fights are optional: travel the route instead.
                alt = (route_world(obs) or 0) & 0x0F
                if not alt & bit:
                    action |= alt
        else:
            _taps["press_at"][bit] = (elapsed, counter)
    _taps["last_pad"] = action & 0x0F
    if in_room:
        action = ward_overlay(obs, action)
        action = talk_mute(obs, action)
    _talk["last_a"] = action & ACTION_A
    action = confusion_premap(obs, action)
    if action & 0x0F:
        same = _taps["aim"] == action & 0x0F
        _taps["aim_held"] = _taps["aim_held"] + 1 if same else 1
        _taps["aim"] = action & 0x0F    # room.c re-aims on every pad frame
    return action


def shot_eta(obs: dict, horizon: int) -> int | None:
    """Frames until the nearest hostile shot's straight path meets the
    hero's hurtbox (x+5..x+10, y+9..y+14, a pixel of margin), or None."""
    px, py = obs["x"], obs["y"]
    best = None
    for shot in obs["projectiles"]:
        w, h = shot_box(shot)
        for eta in range(1, horizon + 1):
            sx = shot["x"] + shot["vx"] * eta
            sy = shot["y"] + shot["vy"] * eta
            if sx + w > px + 4 and sx < px + 12 and sy + h > py + 8 and sy < py + 16:
                if best is None or eta < best:
                    best = eta
                break
    return best


def walks_curtain(obs: dict) -> bool:
    """#1766: a Colossus's curtain (bullet-kit shots) is made to be walked
    through, and there is always one in the air. Warding each time kept a ward
    up 26-45% of Bogheart's fight, a live ward pauses Will (will_support.c),
    and the four heroes with one lost their MAX: they dealt half the damage
    and won nothing, while Picsean, whose hold is a heal, won 8 of 8. A player
    steps aside, and keeps the ward for the last third of the hits."""
    return (obs["hp"] * 3 > obs["hp_max"]
            and any(g.get("giant") for g in obs["hostiles"]))


def ward_wanted(obs: dict) -> bool:
    """#1619: start a hold-B ward now (each kit's own, magic.c cast_ward).

    Flame Ward (Wolfkin, 180 frames of shot-eating wisps), Stoneskin
    (Sauran, a 90+ frame shield) and Thorn Mirror (Vespine, reflects shots)
    last long: any shot on course within WARD_SOON frames starts one.
    Shadow Veil (Corvin) is i-frames for 20+ frames from the cast and eats
    shots within 20 px of it, so the hold starts when the shot is 26-48
    frames out and the release lands just before it. Cure (Picsean) is a
    once-a-room heal: at half HP or below, in a fight."""
    c = obs.get("class_id", -1)
    if not 0 <= c < 5 or obs.get("ward_ticks") or obs.get("ward_cd"):
        return False
    if obs.get("status_kind") in WARD_BLOCKED:
        return False
    now, last = obs.get("loop_counter"), _ward["last"]
    if last is not None and now is not None and (now - last) & 0xFFFF < WARD_RETRY:
        # A refused cast (Cure with healing blocked and nothing to cure, a
        # status the overlay cannot see) changes none of the gates above:
        # without this, the pilot would hold B, with A up, over and over.
        return False
    if obs["mp"] < WARD_COST[c] or obs.get("active_item") in SECONDARY_ITEMS:
        return False
    if c == 3:
        return (not obs.get("cure_used") and bool(obs["hostiles"])
                and obs["hp"] * 2 <= obs["hp_max"])
    if walks_curtain(obs):
        obs = {**obs, "projectiles": [p for p in obs["projectiles"] if not p.get("kit")]}
    if not obs["projectiles"]:
        return False
    if c == 2:
        eta = shot_eta(obs, VEIL_SOON[1])
        return eta is not None and eta >= VEIL_SOON[0]
    return shot_eta(obs, WARD_SOON) is not None


def _ward_passes(obs: dict) -> int:
    """Room-loop passes since the phase began (magic_hold counts passes,
    and a dense room takes 1-3 video frames a pass); frames without one."""
    now = obs.get("loop_counter")
    if now is None or _ward["at"] is None:
        _ward["n"] += 1
        return _ward["n"]
    return (now - _ward["at"]) & 0xFFFF


def _ward_phase(obs: dict, phase: str) -> None:
    _ward.update(hold=0, release=0, at=obs.get("loop_counter"), n=0)
    _ward[phase] = 1


def _ward_charged(obs: dict) -> bool:
    """The cart's own charge (magic_hold) is past MAGIC_HOLD_FRAMES with a
    pass to spare; a hitstop pass holds it back while loop_counter runs."""
    held = obs.get("magic_hold")
    if held is not None:
        return held > MAGIC_HOLD_FRAMES
    return _ward_passes(obs) >= WARD_HOLD


def ward_overlay(obs: dict, action: int) -> int:
    """Hold B with A up until the charge is full, then let it go (the cast)
    with A still up for two passes. The pad bits are the pilot's own, so
    evasion and routing go on during the hold."""
    if _ward["release"]:
        if _ward_passes(obs) >= 2:
            _ward["release"] = 0
        return action & 0x0F
    if not _ward["hold"] and ward_wanted(obs):
        _ward_phase(obs, "hold")
    if _ward["hold"]:
        if _ward_charged(obs) or _ward_passes(obs) >= WARD_HOLD_GIVE_UP:
            _ward_phase(obs, "release")
            _ward["last"] = obs.get("loop_counter")
            return action & 0x0F
        return (action & 0x0F) | ACTION_B
    return action


def _pilot_action(obs: dict, elapsed: int) -> int:
    """Small deterministic survival/combat pilot; no WRAM writes or warps.

    B hero powers charge while B is held and cast when it is released, but
    holding A during the charge is the A+B chord and cancels the spell
    (magic_input). Whatever beat follows a B hold therefore keeps A up for
    two frames so the release actually casts.
    """
    global _b_release_beats, _will_press
    if elapsed == 0:
        reset_pilot()
    if obs.get("screen") == SCREEN_DIALOG:
        # A dialog takes no room input, so the room pilot below never closed
        # one: 3 of 15 stage 1-3 entry runs sat 80-90% on SCREEN_DIALOG
        # (#779). Drop any queued dash or Will beat and pulse the buttons.
        _dash["seq"].clear()
        _will_press = _b_release_beats = 0
        return dialog_action(elapsed)
    track_signature(obs)
    track_pace(obs)
    pilot_puzzles.note_rune_press(obs, elapsed)   # #1688: fights and dashes too
    if _dash["seq"]:
        return _dash["seq"].pop(0)
    if _will_press:
        # Second beat of a MAX: the fresh A press along the lane.
        _will_press = 0
        return _will_lane | ACTION_A
    shed = leech_shed_pad(obs)
    if shed:
        dash_macro(obs, shed)
        return _dash["seq"].pop(0)
    _evade["best_hit"] = EVADE_HORIZON + 1
    # #1061: a locked Trial puzzle (Prism / Rune / Sun) comes first, outside
    # the dither breaker: a strike waits in place for the puzzle to answer.
    action = pilot_puzzles.puzzle_action(obs, elapsed)
    if action is None:
        action = break_dither(obs, _controller_action(obs, elapsed), elapsed)
        if (not action & 0x0F and obs["hostiles"]
                and not corner_holding(obs, elapsed)):
            action |= unstick_step(obs)
        action = talk_guard(obs, action)
    routed = action
    action = evade_filter(obs, action)
    action = reaper_guard(obs, action)
    action = collapse_guard(obs, routed, action)
    action = rune_guard(obs, action)
    action = pit_guard(obs, action)
    action = harvest_guard(obs, action)
    action = grid_guard(obs, action)
    action = fist_guard(obs, action)
    action = pearl_guard(obs, link_guard(obs, action))
    action = well_guard(obs, action)
    if obs["hostiles"] and steps_out_door(obs, action & 0x0F):
        # Mid-fight, a retreat, firing tap or dodge at the entry door walked
        # the hero out of the room. It re-entered into the same pack at the
        # same door and backed out again: a two-room shuttle (stage 1 and 3
        # courts). Hold the pose and keep the attack bits instead.
        blocked = action & 0x0F
        action &= ~0x0F
        if not obs.get("world_mode"):
            # #935: holding still is only safe off the lip. A hero already on
            # the door lip whose every beat backs out (a retreat from a body
            # hugging it: stage-7 room 146 north lip, Void room 192 west lip)
            # froze there under the pack for the rest of the run. Slide along
            # the wall away from the nearest hostile instead, or step back in.
            action |= door_lip_sidestep(obs, blocked)
        if obs.get("world_mode"):
            # #883: Riftwild fights are optional (room.c keeps every graph
            # exit fleeable). Holding still here pinned the hero on a field's
            # edge for 10,000 frames under a stationary enemy whose firing
            # pose lay across the exit. Travel on along the mission route.
            step = (route_world(obs) or 0) & 0x0F
            if not step:
                # #986: on the Warden's own field route_world holds (0) until
                # the arch wakes, so a fight step over the field's edge froze
                # the hero there: 4,500 frames on screen 17's north edge with
                # a Dread Bell at 1 HP 30 px away. Slide along the edge as in
                # a dungeon room (#935) instead.
                step = door_lip_sidestep(obs, blocked)
            action |= step
    counter = obs.get("loop_counter", 0)
    if (_evade["best_hit"] <= DASH_TRIGGER and not obs["iframes"]
            and (_dash["ready_at"] is None
                 or ((counter - _dash["ready_at"]) & 0xFFFF) < 0x8000)):
        # Walking cannot clear it: dodge-dash the best escape direction.
        pad = _evade["best_pad"] or (action & 0x0F)
        if obs.get("world_mode") and steps_out_door(obs, pad, DASH_EXIT_MARGIN):
            # #883: the ~20 px lunge crossed a field's boundary path and
            # dropped the hero back onto the previous screen mid-fight.
            pad = 0
        if pad and dash_into_pit(obs, pad):
            # #1152: a trap pit is open air, so the lunge does not stop at
            # its lip the way it stops at a wall; the hero falls and dies.
            pad = 0
        if pad and onto_reaper(obs, pad, DASH_REACH):
            # #1662: nor into a Reaper's body or told lane; the pad
            # reaper_guard chose is the next best.
            alt = action & 0x0F
            pad = alt if alt and not onto_reaper(obs, alt, DASH_REACH) \
                and not dash_into_pit(obs, alt) else 0
        dash_macro(obs, pad)
        if _dash["seq"]:
            return _dash["seq"].pop(0)
    will = will_max_lane(obs)
    if will and any(void_charging(enemy) for enemy in obs["hostiles"]):
        # #1253: a MAX beat steps into the lane toward the core; mid-charge it
        # walked Wolfkin from the pocket's edge into the Void Lord's body.
        will = 0
    if will and talk_gap(obs, obs["x"], obs["y"]) <= TALK_CLEAR:
        will = 0     # #1853: a MAX needs a fresh A press, and here it talks
    if will and not (action & ACTION_B):
        # First beat: let A go (aiming down the lane) so the next press is
        # a fresh edge; holding A through, as the fire stream does, never
        # spends a banked Will level (room.c fires MAX on pressed A only).
        _set_will(will)
        return will
    if action & ACTION_B:
        _b_release_beats = 2
    elif _b_release_beats:
        _b_release_beats -= 1
        action &= ~ACTION_A
    return action


# #1253: the Void Lord's World Collapse (enemy_boss_volley.c case 8). The
# blast spares a hero within VOID_SAFE_RADIUS (Manhattan) of the announced
# corner, and the core blinks between four fixed anchors every 36 ticks
# (enemy_boss_motion.c case 8): a public, cyclic pattern, like the corner.
VOID_SAFE = ((20, 20), (188, 20), (20, 100), (188, 100))
VOID_ANCHORS = ((40, 32), (104, 32), (160, 64), (104, 40))
VOID_SAFE_RADIUS = 20
VOID_POCKET = 12          # route goal: well inside the blast-safe radius
VOID_HOLD = 4             # then fine-step onto the corner itself
VOID_BODY_MARGIN = 3      # px kept off a contact box on the route
VOID_BODY_COST = 24       # route cost of a cell beside a body: leave, then go round
# A hero covers up to 2 px a decision, and the old pad still lands for a
# frame after a turn (input lag): at 4 px the turn came one step late, and a
# Sauran walking left into corner 0 at y 22 grazed anchor 0's box by 1 px
# when a lag shift put the core there (#1283's CI).
VOID_ALIGN_AHEAD = 6


def void_charging(enemy: dict) -> bool:
    return bool(enemy.get("giant") and enemy.get("pattern") == 8
                and enemy.get("collapse") == 1)


def void_body_touch(px: int, py: int, bodies, margin: int = 0) -> bool:
    """large_boss_contact for a 6-wide giant anchored at each (x, y): the
    box x-2..x+34, y+4..y+28 against the hero's x+5..x+11, y+9..y+15."""
    return any(px + 11 > bx - 2 - margin and px + 5 < bx + 34 + margin
               and py + 15 > by + 4 - margin and py + 9 < by + 28 + margin
               for bx, by in bodies)


def collapse_guard(obs: dict, routed: int, action: int) -> int:
    """#1253: during a World Collapse charge, the route outranks body evasion.

    collapse_action already routes around every anchor's contact box.
    evade_filter's body box is a pixel wider than large_boss_contact on the
    left, so a hero at the pocket's edge read as inside the body when the
    core blinked to anchor 0: its 'escape' walked into the body, or it stood
    still ~20 frames beside anchor 3 and the blast caught it. Keep the routed
    pad unless a shot would meet it; never take a pad whose next poses touch
    a body when the routed pad does not."""
    void = next((enemy for enemy in obs["hostiles"] if void_charging(enemy)), None)
    pad, want = action & 0x0F, routed & 0x0F
    if void is None or pad == want:
        return action
    bodies = VOID_ANCHORS + ((void["x"], void["y"]),)
    want_path = _path(obs, want)
    if any(void_body_touch(x, y, bodies) for x, y in want_path[:8]):
        return action
    if (_first_hit(obs, want_path) > EVADE_HORIZON
            or any(void_body_touch(x, y, bodies) for x, y in _path(obs, pad)[:8])):
        _evade["best_pad"] = want
        _evade["best_hit"] = EVADE_HORIZON + 1
        return (action & ~0x0F) | want
    return action


def _void_route(tiles: list[int], room_w: int, room_h: int,
                start: tuple[int, int], goals: set, clear) -> tuple:
    """Cheapest walk to a goal cell: each step costs 1, plus VOID_BODY_COST
    onto a cell beside a body. A hard ban (BFS allow) left no route at all
    for a hero who started inside a margin (#1253: Corvin at (67, 38) beside
    anchor 0), and the unbanned fallback walked straight through the box."""
    parent = {start: None}
    best = {start: 0}
    heap = [(0, start)]
    while heap:
        cost, cur = heapq.heappop(heap)
        if cost > best[cur]:
            continue
        if cur in goals:
            return cur, parent
        x, y = cur
        for nxt in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            if not cell_open(tiles, room_w, room_h, *nxt):
                continue
            c = cost + 1 + (0 if clear(nxt) else VOID_BODY_COST)
            if c < best.get(nxt, 1 << 30):
                best[nxt], parent[nxt] = c, cur
                heapq.heappush(heap, (c, nxt))
    return None, parent


def collapse_action(obs: dict, void: dict) -> int:
    """Reach the announced corner without touching the Void Lord.

    #1253: the straight walk the pilot used crossed the body, and the core
    blinked 64 px onto heroes on their way (5 of 13 close body hits in the
    stage-9 deaths); it also stopped at 16 px, the pocket's edge, where
    anchor 0's box reaches. Route around every anchor's box (the core is on
    one of them, or about to be), then hold the corner itself.
    """
    px, py = obs["x"], obs["y"]
    sx, sy = VOID_SAFE[void.get("safe_slot", 0) & 3]
    if abs(sx - px) + abs(sy - py) <= VOID_HOLD:
        return 0
    bodies = VOID_ANCHORS + ((void["x"], void["y"]),)
    tiles, room_w, room_h = observation_grid(obs)

    def pose(cell):
        return cell[0] * 8 - 2, cell[1] * 8 - 8

    def clear(cell):
        return not void_body_touch(*pose(cell), bodies, VOID_BODY_MARGIN)

    start = (max(0, min(room_w - 2, (px + 2) // 8)),
             max(0, min(room_h - 2, (py + 8) // 8)))
    goals = {(x, y) for y in range(room_h - 1) for x in range(room_w - 1)
             if abs(x * 8 - 2 - sx) + abs(y * 8 - 8 - sy) <= VOID_POCKET
             and cell_open(tiles, room_w, room_h, x, y) and clear((x, y))}
    if start not in goals:
        found, parent = _void_route(tiles, room_w, room_h, start, goals, clear)
        if found is not None:
            while parent[found] != start:
                found = parent[found]
            ddx, ddy = found[0] - start[0], found[1] - start[1]
            step = grid_step_action(obs, start, ddx, ddy)
            sdx, sdy = pad_delta(step)
            if void_body_touch(px + VOID_ALIGN_AHEAD * sdx, py + VOID_ALIGN_AHEAD * sdy,
                               bodies, VOID_BODY_MARGIN):
                # The route was checked on the cell's aligned pose, up to 7 px
                # off the real one: a hero walking a clear column 4 px right
                # of it went up anchor 0's flank. Align across the step first,
                # VOID_ALIGN_AHEAD px ahead.
                ax, ay = pose(start)
                fix = axis_action(ax - px, 0) if ddy else axis_action(0, ay - py)
                fdx, fdy = pad_delta(fix)
                if ((ax, ay)[0 if ddy else 1] != (px, py)[0 if ddy else 1]
                        and pose_open(obs, px + fdx, py + fdy)
                        and not void_body_touch(px + fdx, py + fdy, bodies)):
                    return fix
            return step
    # In the pocket (or no route): step for the corner. A goal cell's pose
    # can be 7 px off the real one, inside anchor 0's band, where every
    # 1 px step still overlaps it: take the step that is clear 3 px on, then
    # the one nearest the corner (holding still there waited for the blink).
    dx, dy = sx - px, sy - py
    primary = axis_action(dx, dy)
    if abs(dx) >= abs(dy):
        secondary = ACTION_DOWN if dy >= 0 else ACTION_UP
    else:
        secondary = ACTION_RIGHT if dx >= 0 else ACTION_LEFT
    best, best_key = 0, None
    for action in (primary, secondary, primary | secondary):
        step_x, step_y = pad_delta(action)
        if not pose_open(obs, px + step_x, py + step_y):
            continue
        ax, ay = px + 3 * step_x, py + 3 * step_y
        key = (void_body_touch(ax, ay, bodies), abs(sx - ax) + abs(sy - ay))
        if best_key is None or key < best_key:
            best, best_key = action, key
    return best


def _controller_action(obs: dict, elapsed: int) -> int:
    px, py = obs["x"], obs["y"]
    class_id = obs["class_id"]
    # World Collapse visibly announces one safe corner for 132 frames. Honor
    # that player-facing cue before generic projectile reactions; otherwise
    # the isolated boss curriculum measured a pilot ignoring the encounter's
    # defining mechanic, not the cartridge's actual Normal balance.
    # #1253: only the charge (collapse 1) flickers a corner. 2 and 3 are the
    # act's lance and rift beats after the blast, with the old corner stale:
    # running there spent 15-25% of the stage-9 fight off the boss.
    void = next((enemy for enemy in obs["hostiles"] if void_charging(enemy)), None)
    if void is not None:
        return collapse_action(obs, void)
    # #202: plain dodging lives in evade_filter (every shot, every
    # direction), so this beat keeps attacking. Sauran taps B on an
    # approaching lane while stepping perpendicular. #1619: a one-beat B is
    # the tap spell (1 MP), not the ward. For Sauran it is worth keeping:
    # with it gone, the stage-9 boss fell 3 times in 32 seeds, against 16.
    # Picsean no longer taps here: its taps spent the MP that Cure needs,
    # and with them it beat the stage-4 boss 11 times in 32, against 19
    # without (main, which never cast Cure: 2). The hold-B wards are
    # ward_overlay's (controller_action).
    if (class_id == 1 and obs["active_charge"] == 0
            and obs["shield_timer"] == 0 and obs["mp"] >= 2
            and not _ward["hold"]):
        threats = []
        for shot in obs["projectiles"]:
            if shot.get("kit") and walks_curtain(obs):
                continue
            w, h = shot_box(shot)
            for eta in range(1, 31):
                sx = shot["x"] + shot["vx"] * eta
                sy = shot["y"] + shot["vy"] * eta
                if (sx + w > px + 4 and sx < px + 12
                        and sy + h > py + 5 and sy < py + 13):
                    threats.append((eta, shot))
                    break
        if threats:
            _, shot = min(threats, key=lambda item: item[0])
            if abs(shot["vx"]) >= abs(shot["vy"]):
                dodge = ACTION_DOWN if shot["y"] < py + 8 else ACTION_UP
            else:
                dodge = ACTION_RIGHT if shot["x"] < px + 8 else ACTION_LEFT
            return dodge | ACTION_B
    if obs["hostiles"] and obs.get("world_mode") and (
            obs.get("world_screen") != world_goal_screen(obs)[0]
            or world_goal_screen(obs)[1]):
        # #883: a Riftwild field's fights are optional; only the regional
        # Warden's kill wakes the arch. Duelling field packs kept the pilot
        # off its route (a regrowing BrambleSpr held one hero on screen 23
        # for 10,000 frames). Off the Warden's field, travel and fire along
        # the way; evade_filter still steps off incoming shots.
        step = route_world(obs)
        if step:
            return step | ACTION_A
    if class_id == 0 and (dusk_linked(obs) or dusk_link_soon(obs)):
        return linked_blade_action(obs)
    if class_id != 0 and dusk_linked(obs):
        return link_stand_off(obs)
    if obs["hostiles"]:
        enemy = pick_target(obs, elapsed)
        if enemy.get("hexa_target"):
            # #1300 step 4: the open heart, or, with no brood alive, the
            # point where the next one is summoned (observe() chose).
            tx, ty = enemy["hexa_target"]
            enemy = {**enemy, "x": tx, "y": ty}
        elif enemy.get("briar_target"):
            action = briar_action(obs, enemy, elapsed)
            if action is not None:
                return action
        elif enemy.get("kiln_target"):
            # #1480: the Kiln King's bricks are armour. Its firebox door
            # (open) takes hits, and a smoking chimney chokes on a shot
            # (observe() chose which). A shut door with no smoke is still the
            # spot to hold a lane on: it opens there.
            tx, ty, hb = enemy["kiln_target"]
            spot = {**enemy, "x": tx, "y": ty, "hitbox": hb, "giant": False}
            reach = FIRE_RANGES[class_id]
            out = kiln_escape(obs, enemy["kiln_box"])
            if out:
                return out

            def lane_ok(px, py, spot=spot, box=enemy["kiln_box"],
                        opened=enemy["kiln_open"],
                        soft=enemy.get("kiln_soft", False)):
                return kiln_lane_clear(obs, spot, reach, px, py, box, opened,
                                       soft)

            lane = hostile_firing_action(obs, spot, reach)
            if lane and lane_ok(obs["x"], obs["y"]):
                # Tap the pad only to turn: an aim tap also walks a pixel,
                # and the planner's walls (observation_grid) are not the
                # cart's, so taps toward the door from right under it
                # walked a melee hero into the burning body.
                if KILN_FACE.get(lane) == obs.get("facing"):
                    return ACTION_A
                return (lane | ACTION_A) if elapsed % 8 < 2 else ACTION_A
            step = route_to_hostile(obs, spot, reach, 16, lane_ok)
            if step:
                return step
        elif enemy.get("wyrm_target"):
            # The cart's collision (the standing body's statue box is
            # painted only without overlays) and the pilot's keep-outs.
            action = wyrm_action(enemy["wyrm_target"], px, py, elapsed,
                                 lambda x, y: (pose_open(obs, x, y, False)
                                               and pose_open(obs, x, y)),
                                 obs.get("facing"),
                                 WYRM_BACK if class_id in ROOM_RANGE else 0)
            if action is not None:
                return action
        elif enemy.get("bog_target"):
            bog = enemy["bog_target"]
            ways = bog_dry_ways(obs, bog, BOG_LOW if class_id else 0)
            if class_id in ROOM_RANGE:
                action = bog_stand_back(bog, px, py, elapsed, ways)
            elif class_id == 4:
                action = bog_stand_back(bog, px, py, elapsed, ways, BOG_BACK_VESPINE)
            else:
                action = bog_action(bog, px, py, elapsed, ways)
            if action is not None:
                return action
        elif enemy.get("hydra_target"):
            # #1391: the huge Hydra's core sits in the coil, which is armour
            # (#1352); only its heads take hits. Aim at the nearest head
            # observe() chose; observation_grid walls the coil off.
            tx, ty = enemy["hydra_target"]
            enemy = {**enemy, "x": tx, "y": ty}
        elif enemy.get("giant") and enemy.get("pattern") == DUSK_SKIN:
            # #1582: Duskharrow's contact box is 36x24 about (x + 16, y + 16)
            # (large_boss_contact), but spacing below is measured from the
            # body's top-left. From the east or south flank a hero 16 px
            # "out" stood inside the robe: half of all hits were the body.
            # Measure from the robe's centre, as a player reads it.
            enemy = {**enemy, "x": enemy["x"] + 8, "y": enemy["y"] + 8}
            if class_id in (2, 3):
                back = hunt_back_off(obs)
                if back:
                    return back
        dx, dy = enemy["x"] - px, enemy["y"] - py
        reach = max(abs(dx), abs(dy))
        still = target_still(obs, enemy, elapsed)   # every beat (#1596)
        # These are controller safety lanes, not ROM buffs. They mirror the
        # measured per-class spacing used by the full mGBA victory pilot:
        # Wolfkin can work inside its 64px Fang lane, while ranged kits should
        # not volunteer for colossal body contact.
        retreat_ranges = (24, 48, 48, 56, 36)
        # Tail Spike and Stinger travel 48px from a near-body origin. Holding
        # them at a nominal 48–52px center distance produced visually aligned
        # attacks that expired just before the weak point. Keep their firing
        # poses inside that physical lane; ranged kits retain room-scale space.
        # Wolfkin's A is the Claw Sword (#197): the d-pad stab reaches about
        # 32 px past the hero's body, so a 64 px "lane" swung at air.
        fire_ranges = FIRE_RANGES
        retreat = retreat_ranges[class_id]
        if class_id == 1 and not enemy.get("giant"):
            # #814: Sauran's Tail Spike lands about 48 px out. A 48 px retreat
            # with a 52 px firing pose kept the tank backing off without
            # firing (only Corvin/Picsean fire while retreating), so its
            # spikes landed short: 0/18 entry rooms cleared, mostly at the
            # time cap at near-full HP. The 10-HP, DEF-2 tank stands inside
            # its own reach against room enemies; Colossus spacing unchanged.
            retreat = SAURAN_ROOM_RETREAT
            fire_ranges = FIRE_RANGES[:1] + (SAURAN_ROOM_FIRE,) + FIRE_RANGES[2:]
        elif class_id == 4 and not enemy.get("giant"):
            # #835: the same fault for Vespine's short Stinger (36 px retreat,
            # 52 px pose: 5/18 entry rooms, mostly at the time cap). Swept on
            # stages 1-9: 24/40 cleared more but died more; 30/40 timed out
            # again; 24/44 kept the most clears with the fewest deaths.
            retreat = VESPINE_ROOM_RETREAT
            fire_ranges = FIRE_RANGES[:4] + (VESPINE_ROOM_FIRE,)
        if class_id != 0 and enemy.get("giant") and enemy.get("pattern") == GOLEM_SKIN:
            action = golem_from_range(obs, enemy, fire_ranges[class_id], elapsed)
            if action is not None:
                return action
        if reach < retreat:
            if enemy.get("giant"):
                aim = axis_action(dx, dy)
                lane = hostile_firing_action(
                    obs, enemy, fire_ranges[class_id])
                # #202: damage only lands while standing in a lane (moving
                # with A held fires along the move), so hold the lane and
                # fire; evade_filter steps off it when a shot or the body
                # itself (a giant hazard) closes in. Orbit only without one.
                if lane and not hazard_score(obs, px, py):
                    return (lane | ACTION_A) if elapsed % 8 < 2 else ACTION_A
                return giant_orbit_action(obs, enemy, aim)
            # Corvin and Picsean are room-range attackers. Four contact
            # enemies can keep them permanently inside their preferred
            # spacing; blindly retreating then records zero damage while the
            # pilot scrapes the boundary until death. When a real cardinal
            # lane is already open, spend one beat in four facing/firing and
            # use the other three to preserve space. This is ordinary
            # controller kiting, not hidden aim or a cartridge-side assist.
            # #1596: a still body hittable only from in here is engaged,
            # not backed off from; that beat owns the lane tap too (the tap
            # below walks a pixel in, and nothing would walk it back out).
            beat = engage_still(obs, enemy, fire_ranges[class_id], retreat,
                                elapsed, still)
            if beat is not None:
                return beat
            lane = hostile_firing_action(obs, enemy, fire_ranges[class_id])
            # #978: every kit takes the lane beat, not only Corvin/Picsean.
            # A chasing Orc holds itself inside Sauran's and Vespine's 24 px
            # retreat radius; they backed along the court's top wall for 587
            # frames with a clear lane and never fired (stage-6 room 141).
            # #1063: a contracted Fold Star is open for 60 frames; backing
            # off three beats in four spent its window walking away from it.
            # Not Wolfkin: its Claw lane sits inside the bloom, and striking
            # every beat there added Normal deaths in the stage-2/3 courts.
            if lane and (elapsed % 4 == 0
                         or (class_id != 0 and fold_open(enemy))):
                # #1661: an aim tap walks a pixel. Already facing the lane,
                # never let it walk the feet centre onto spikes: fire alone.
                tx, ty = pad_delta(lane)
                if not lands_on_hazard(obs, px + tx, py + ty):
                    return lane | ACTION_A
                if KILN_FACE.get(lane) == obs.get("facing"):
                    return ACTION_A
            if (class_id in (2, 3) and not lane
                    and not enemy["vx"] and not enemy["vy"]):
                # #912: path-aware retreat (room-range kits; Sauran held a
                # pose 600 frames under it on the stage-3 states). A body that is not moving cannot
                # close the gap, so back out along the route to a lane at or
                # beyond the retreat radius rather than straight away from
                # it. Straight away left Corvin (court retreat 48) shuttling
                # 1 px for 3000 frames: its only far lanes lay beneath a
                # body in a pillar nook (stage 4 court room 66), and the
                # route there turned back across the radius every beat.
                _route_outside["found"] = False
                step = route_to_hostile(obs, enemy, fire_ranges[class_id],
                                        retreat)
                if step and _route_outside["found"]:
                    sx, sy = pad_delta(step & 0x0F)
                    if max(abs(dx - sx), abs(dy - sy)) >= 16:
                        return step
            # Retreating while holding A aims the attack away from the target.
            # Preserve spacing first, then reacquire a cardinal lane.
            back = ordinary_retreat_action(obs, enemy)
            bx, by = pad_delta(back)
            key = _target_key(obs, enemy)
            committed = (_corner["key"] == key
                         and 0 <= _corner["until"] - elapsed <= CORNER_COMMIT)
            if committed or not pose_open(obs, px + bx, py + by):
                # #1661: cornered, so this retreat is a wall press (or was,
                # a few beats ago). Fight from here instead.
                corner = cornered_lane_action(obs, enemy,
                                              fire_ranges[class_id])
                if corner:
                    if not committed:
                        _corner.update(key=key, until=elapsed + CORNER_COMMIT)
                    return corner
            return back

        aim = hostile_firing_action(obs, enemy, fire_ranges[class_id])
        if not aim:
            # Approaching and attacking cannot share a beat unless the route
            # direction also happens to be the firing direction. Keeping them
            # separate makes controller telemetry honest and avoids spraying
            # into cover while navigating around it.
            # #893: a lane inside the retreat radius only feeds the retreat
            # above, so prefer lanes outside it.
            if _solid_wall["n"] >= SOLID_WALL_FRAMES:
                step = route_to_hostile(
                    obs, enemy, fire_ranges[class_id], retreat,
                    lambda x, y: solid_clear(obs, x, y),
                    lambda cell: solid_clear(obs, cell[0] * 8 - 2, cell[1] * 8 - 8))
                if step:
                    return step
            return route_to_hostile(obs, enemy, fire_ranges[class_id], retreat)
        _solid_wall["n"] = 0

        # A four-beat B tap; controller_action keeps A up while it releases.
        if elapsed % 180 < 4 and obs["mp"] >= 1:
            return aim | ACTION_B
        if elapsed % (8 if enemy.get("giant") else 24) < (2 if enemy.get("giant") else 4):
            # Refresh facing after a dodge or path step. Neutral A beats below
            # preserve the lane without continuously walking into the boss.
            return aim | ACTION_A
        return ACTION_A
    loot = loot_target(obs)
    if loot is not None:
        _loot["spent"] += 1
        return route_to_pickup(obs, loot)
    sigils = [pickup for pickup in obs.get("pickups", [])
              if pickup["kind"] == 11]
    if sigils:
        sigil = min(sigils, key=lambda item: abs(item["x"] - px)
                    + abs(item["y"] - py))
        return route_to_pickup(obs, sigil)
    return route_to_exit(obs, elapsed) | ACTION_A


def settle_checkpoint(env: QuintraPyBoyEnv, obs: dict) -> tuple[dict, int]:
    """Release input and wait for an atomic, fully generated room frame."""
    stable = 0
    advanced = 0
    context = None
    while advanced < 240:
        obs, _, terminal, _ = env.step(0, 1)
        advanced += 1
        current = (obs["screen"], obs["room"], obs["world_mode"],
                   obs["world_screen"])
        generated = (obs["screen"] == SCREEN_ROOM
                     and not any(tile & 0x80 for tile in obs["tiles"]))
        stable = stable + 1 if generated and current == context else 0
        context = current
        if terminal:
            return obs, advanced
        if stable >= 8:
            return obs, advanced
    raise RuntimeError("checkpoint never reached a stable generated room")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--out", type=Path, default=ROOT / "tmp/timed-states")
    parser.add_argument("--state", type=Path,
                        help="manifest-backed starting checkpoint")
    parser.add_argument("--class-id", type=int, default=0)
    parser.add_argument("--difficulty", choices=("normal", "easy"), default="easy")
    parser.add_argument("--minutes", type=int, default=30,
                        help="total emulated minutes (default: 30)")
    parser.add_argument("--checkpoint-minutes", type=int, default=5,
                        help="emulated minutes per new state (default: 5)")
    parser.add_argument("--total-frames", type=int,
                        help=argparse.SUPPRESS)
    parser.add_argument("--checkpoint-frames", type=int,
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.rom = args.rom.resolve()
    total_frames = args.total_frames or args.minutes * 60 * 60
    checkpoint_frames = args.checkpoint_frames or args.checkpoint_minutes * 60 * 60
    if total_frames < 1 or checkpoint_frames < 1:
        parser.error("frame/minute durations must be positive")

    args.out.mkdir(parents=True, exist_ok=True)
    env = QuintraPyBoyEnv(args.rom)
    active_state = args.state
    curriculum_match = ENTRY_STATE_RE.fullmatch(args.state.name) if args.state else None
    curriculum_stage = int(curriculum_match.group(1)) if curriculum_match else None
    curriculum_champion = curriculum_match.group(2) if curriculum_match else None
    curriculum_suffix = curriculum_match.group(3) or "" if curriculum_match else ""
    curriculum_advances = 0
    last_checkpoint_progress = None

    def restart() -> dict:
        if active_state:
            return env.load_state(active_state)
        return env.reset(args.class_id, difficulty=args.difficulty)

    records = []
    elapsed = 0
    restarts = 0
    next_checkpoint = checkpoint_frames
    try:
        obs = restart()
        while elapsed < total_frames:
            frames = min(4, total_frames - elapsed)
            obs, reward, terminal, info = env.step(controller_action(obs, elapsed), frames)
            elapsed += frames
            if terminal:
                restarts += 1
                obs = restart()
            if elapsed >= next_checkpoint:
                obs, settling_frames = settle_checkpoint(env, obs)
                elapsed += settling_frames
                if env.is_terminal(obs):
                    restarts += 1
                    obs = restart()
                progress = (obs["stage"], obs["room"], obs["bosses"],
                            obs["world_mode"], obs["world_screen"])
                advanced_to = None
                # A five-minute snapshot is not useful when every later file
                # captures the same solved boss room or route lip. If this run
                # began from a manifest-bound stage-entry curriculum and made
                # no forward progression for a whole checkpoint interval,
                # advance to the next matching entry state. Each segment is
                # still played with ordinary controller input; the explicit
                # external-state jump is recorded rather than hidden.
                if (last_checkpoint_progress is not None
                        and progress <= last_checkpoint_progress
                        and curriculum_stage is not None
                        and curriculum_champion is not None):
                    target_stage = max(curriculum_stage + 1, obs["stage"])
                    if target_stage <= 9:
                        candidate = args.state.parent / (
                            f"quintra-stage-{target_stage:02d}-entry-"
                            f"{curriculum_champion}{curriculum_suffix}.pyboy")
                        if candidate.exists():
                            active_state = candidate
                            obs = env.load_state(active_state)
                            curriculum_stage = target_stage
                            curriculum_advances += 1
                            advanced_to = target_stage
                            progress = (obs["stage"], obs["room"], obs["bosses"],
                                        obs["world_mode"], obs["world_screen"])
                last_checkpoint_progress = progress
                label_minutes = next_checkpoint // (60 * 60)
                label = f"{label_minutes:04d}m" if label_minutes else f"{next_checkpoint:06d}f"
                path = env.save_state(args.out / f"quintra-training-{label}.pyboy")
                obs = env.observe()
                records.append({
                    "file": path.name,
                    "sha256": sha256(path),
                    "scheduled_frames": next_checkpoint,
                    "elapsed_frames": elapsed,
                    "stage": obs["stage"],
                    "room_counter": obs["room"],
                    "difficulty": obs["difficulty"],
                    "class_id": obs["class_id"],
                    "hp": obs["hp"],
                    "restarts": restarts,
                    "curriculum_advance": advanced_to,
                })
                print(f"[timed-states] {label}: stage {obs['stage']} room {obs['room']} "
                      f"HP {obs['hp']}/{obs['hp_max']}"
                      f"{' advance=' + str(advanced_to) if advanced_to else ''}"
                      f" -> {path}")
                next_checkpoint += checkpoint_frames
    finally:
        env.close()

    manifest = {
        "format": "PyBoy save_state",
        "pyboy_version": version("pyboy"),
        "rom": args.rom.name,
        "rom_sha256": sha256(args.rom),
        "checkpoint_interval_frames": checkpoint_frames,
        "source_state": str(args.state) if args.state else None,
        "source_state_sha256": sha256(args.state) if args.state else None,
        "policy_sha256": sha256(Path(__file__)),
        "starting_difficulty": args.difficulty if not args.state else None,
        "restarts": restarts,
        "curriculum_advances": curriculum_advances,
        "stall_advance_enabled": bool(curriculum_match),
        "states": records,
    }
    manifest_path = args.out / "manifest.json"
    temp = manifest_path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(manifest, indent=2) + "\n")
    temp.replace(manifest_path)

    # Publication is not complete until every manifest-bound file restores in
    # a fresh emulator with its recorded player-visible context. This catches
    # truncated state writes and stale ROM/PyBoy metadata immediately instead
    # of handing the tester a broken five-minute checkpoint.
    verifier = QuintraPyBoyEnv(args.rom)
    try:
        for record in records:
            restored = verifier.load_state(args.out / record["file"])
            if (restored["stage"] != record["stage"]
                    or restored["room"] != record["room_counter"]
                    or restored["difficulty"] != record["difficulty"]
                    or restored["class_id"] != record["class_id"]
                    or restored["hp"] <= 0):
                raise RuntimeError(
                    f"periodic checkpoint restored wrong context: {record['file']}")
    finally:
        verifier.close()
    print(f"[timed-states] verified {len(records)} periodic checkpoint(s)")


if __name__ == "__main__":
    main()
