#!/usr/bin/env python3
"""Where the dungeon Compass draws a cell (#328).

The 6x5 layout sits at a seed-and-stage offset inside a 9x8 frame, and the
screen is a 6x5 window on that frame that follows the hero. So a cell no
longer has a fixed screen position, and a cell outside the window is not
drawn at all. Host mirror of src/game/map_frame.c; tests ask this module
where a node is instead of hard-coding its tile.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRID_W = 6
FRAME_PAD = 3          # offsets are 0..3 on each axis
VIEW_LEAD = 2          # view cells west and north of the hero
VIEW_COLS, VIEW_ROWS = 6, 5
# Node positions with no shift: the old fixed layout.
BASE_GX = (1, 4, 7, 10, 13, 16)
BASE_GY = (2, 5, 8, 11, 14)

_ADDR = {}


def _addr(name):
    if name not in _ADDR:
        noi = (ROOT / "rom/working/quintra.noi").read_text()
        match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi)
        if not match:
            raise RuntimeError(f"missing symbol {name}")
        _ADDR[name] = int(match.group(1), 16)
    return _ADDR[name]


def col_row(cell):
    """Layout column and row of a local cell; odd rows run east to west."""
    row, col = divmod(cell, GRID_W)
    return ((GRID_W - 1 - col) if row & 1 else col), row


def frame_offset(seed, stage):
    """(ox, oy): where the layout sits in the frame for this run and stage."""
    h = (seed ^ (seed >> 8) ^ (seed >> 16) ^ (seed >> 24)) & 0xFF
    h ^= h >> 4
    h = (h + stage * 7) & 0xFF
    return h & FRAME_PAD, (h >> 2) & FRAME_PAD


def view_origin(hero):
    """First frame cell shown on one axis for a hero at frame cell `hero`."""
    return min(max(hero - VIEW_LEAD, 0), FRAME_PAD)


def opening_origin(hero, goal, size):
    """Opening view origin on one axis (#436): the hero lead above, moved
    just enough to bring the ! goal (frame cell, or None) on screen."""
    v = view_origin(hero)
    if goal is not None:
        v = min(max(v, max(hero, goal) - (size - 1)), min(hero, goal))
    return v


def expected_shift(seed, stage, here, goal=None):
    """(dx, dy) in cells that the cartridge should apply for this state.
    `goal` is the ! cell (cartridge _map_view_goal); None ignores it."""
    ox, oy = frame_offset(seed, stage)
    col, row = col_row(here)
    gc = gr = None
    if goal is not None and goal < 30:
        gc, gr = col_row(goal)
        gc, gr = gc + ox, gr + oy
    return (ox - opening_origin(col + ox, gc, VIEW_COLS),
            oy - opening_origin(row + oy, gr, VIEW_ROWS))


def view_shift(pb):
    """(dx, dy) in tiles that the open Compass applied (cartridge WRAM)."""
    def signed(value):
        return value - 256 if value > 127 else value
    # map_view_dx/dy borrow reach_queue bytes 278..279 (SCRATCH_MAP_SHIFT, #572, #714).
    shift = _addr("_reach_queue") + 278
    return (signed(pb.memory[shift]), signed(pb.memory[shift + 1]))


def depth_mark(seed, stage, row):
    """Number shown beside a layout row: its row in the frame, from 1."""
    return row + frame_offset(seed, stage)[1] + 1


def view_cell(pb, cell):
    """(view column, view row) of a cell, either may be off the window."""
    dx, dy = view_shift(pb)
    col, row = col_row(cell)
    return col + dx // 3, row + dy // 3


def node_xy(pb, cell):
    """Top-left tile of a cell's 2x2 node, or None when it is off screen."""
    vc, vr = view_cell(pb, cell)
    if not (0 <= vc < VIEW_COLS and 0 <= vr < VIEW_ROWS):
        return None
    return BASE_GX[vc], BASE_GY[vr]


def shifted(pb, x, y):
    """An old fixed grid tile position moved by the open Compass's shift."""
    dx, dy = view_shift(pb)
    return x + dx, y + dy
