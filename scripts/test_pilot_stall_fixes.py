#!/usr/bin/env python3
"""The PyBoy pilot clears the stage 7-8 pos_stalls left after #935 (#940).

Three ways the pilot stood still while the cart was fine (a fourth stall, a
Vault Hand that never surfaced in a wide room, was a cart bug: see
test_vault_hand.py's scrolling-room case):

  * Confusion (HUD "CONFUS") remaps the d-pad (status_kind.c remap_dirs).
    The pilot planned in world directions, so a mirrored pad walked Sauran
    into a hedge for 600+ frames on Riftwild screen 16. confusion_premap()
    presses the bits the remap turns into the planned move.
  * A Riftwild screen is left over the column (x + 8) >> 3 (N/S) or row
    (y + 12) >> 3 (E/W) that room.c reads, not the pilot's BFS cell.
    Wolfkin pushed UP at x = 101 for 3600+ frames on screen 27 while its
    cell was path and the cart's column was grass. route_world lines up
    first.
  * A body inside the real camera view without EF_ON_SCREEN was hidden by
    the cart itself (Vault Hand, Shade, Veil Magus limbo). is_vanished()
    drops it from the fight; Corvin held a firing pose on one for 600+
    frames in the stage-8 court (room 163).

The remap table and the Confusion id are pinned to the C source. No ROM.

  uv run --with pyboy python scripts/test_pilot_stall_fixes.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_A, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP)

failures: list[str] = []
J = {"J_UP": ACTION_UP, "J_RIGHT": ACTION_RIGHT, "J_DOWN": ACTION_DOWN,
     "J_LEFT": ACTION_LEFT}


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def mirrors() -> None:
    src = (ROOT / "src/game/status_kind.c").read_text()
    body = src[src.index("static u8 remap_dirs"):]
    body = body[:body.index("return out;")]
    blocks = re.split(r"\}\s*else", body)
    tables = []
    for block in blocks:
        pairs = re.findall(r"value & (J_\w+)\) out \|= (J_\w+);", block)
        if pairs:
            tables.append({J[a]: J[b] for a, b in pairs})
    check(tuple(tables) == pilot._CONFUSION_REMAP,
          f"_CONFUSION_REMAP mirrors status_kind.c remap_dirs ({len(tables)} modes)")
    enum = (ROOT / "src/game/status.h").read_text()
    names = re.findall(r"^\s*(QSTATUS_\w+)", enum[enum.index("QSTATUS_NONE"):], re.M)
    check(names.index("QSTATUS_CONFUSION") == pilot.STATUS_CONFUSION,
          f"STATUS_CONFUSION == QSTATUS_CONFUSION ({names.index('QSTATUS_CONFUSION')})")


def confusion() -> None:
    def premap(mode: int, action: int, status: int = pilot.STATUS_CONFUSION) -> int:
        return pilot.confusion_premap(
            {"status_kind": status, "confusion_mode": mode}, action)

    check(premap(1, ACTION_RIGHT | ACTION_A) == ACTION_LEFT | ACTION_A,
          "mirrored pad: RIGHT is pressed as LEFT, A kept")
    check(premap(1, ACTION_UP) == ACTION_UP, "mirrored pad: UP stays UP")
    check(premap(2, ACTION_DOWN | ACTION_RIGHT) == ACTION_UP | ACTION_LEFT,
          "half turn: DOWN+RIGHT is pressed as UP+LEFT")
    check(premap(0, ACTION_RIGHT) == ACTION_UP,
          "quarter turn: RIGHT is pressed as UP (UP moves right)")
    check(premap(3, ACTION_RIGHT) == ACTION_DOWN,
          "axes swap: RIGHT is pressed as DOWN")
    check(premap(1, ACTION_RIGHT, status=0) == ACTION_RIGHT,
          "no Confusion: the pad is untouched")
    # Round trip: every premapped pad moves the way it was planned.
    for mode, remap in enumerate(pilot._CONFUSION_REMAP):
        for want in J.values():
            pressed = premap(mode, want)
            check(remap[pressed] == want,
                  f"mode {mode}: planned {want:#x} pressed {pressed:#x} moves {remap[pressed]:#x}")


def vanished() -> None:
    o = {"camera_x": 6, "camera_y": 68}
    check(pilot.is_vanished(o, {"x": 80, "y": 200, "on_screen": False}),
          "a hidden Hand at the (80, 200) limbo point inside the view is vanished")
    check(not pilot.is_vanished(o, {"x": 224, "y": 224, "on_screen": False}),
          "an unflagged body outside the view is only asleep (still a target)")
    check(not pilot.is_vanished(o, {"x": 80, "y": 100, "on_screen": True}),
          "a flagged body is not vanished")
    check(not pilot.is_vanished(o, {"x": 80, "y": 100}),
          "a compact-room body (no flag reported) is not vanished")


def field(exit_side: str) -> list[int]:
    w = h = 31
    tiles = [35] * (w * h)                       # BGT_GRASS
    for i in range(w):
        tiles[i] = tiles[(h - 1) * w + i] = 39  # tree line
        tiles[i * w] = tiles[i * w + w - 1] = 39
    if exit_side == "N":
        for x in range(7, 13):                   # screen 27's top row
            tiles[x] = pilot.BGT_PATH
        tiles[13] = 35                           # grass beside the path
    else:
        for y in range(6, 12):
            tiles[y * w + w - 1] = pilot.BGT_PATH
    return tiles


def world_obs(tiles: list[int], x: int, y: int) -> dict:
    return dict(world_mode=True, world_screen=0, world_tiles=tiles,
                world_width=248, world_height=248, tiles=tiles[:20 * 17],
                x=x, y=y, riftwild_flags=0x04, bosses=1, room=19,
                entered_from=0xFF, hostiles=[], projectiles=[])


def route(o: dict, direction: int) -> int | None:
    """route_world toward one exit side, after the arrival settle window."""
    real = pilot.world_next_dir
    pilot.world_next_dir = lambda screen, goal: direction
    try:
        pilot.reset_pilot()
        act = None
        for _ in range(pilot.WORLD_SETTLE_CALLS + 1):
            act = pilot.route_world(o)
        return act
    finally:
        pilot.world_next_dir = real


def edges() -> None:
    # Screen 27 after stage 8: the north path is columns 7..12 and column 13
    # is grass. At x = 101 the BFS cell (x + 2) // 8 = 12 is path but the
    # cart's column (x + 8) >> 3 = 13 is not: pushing UP never left. The
    # grass let grid_step_action predict a corner slide that the cart does
    # not make against the world's top edge.
    act = route(world_obs(field("N"), 101, 0), 0)
    check(act == ACTION_LEFT,
          f"north edge off the cart's column: line up first (got {act:#x}, want LEFT)")
    act = route(world_obs(field("N"), 94, 0), 0)
    check(act == ACTION_UP, f"north edge on the cart's column: push out (got {act:#x})")
    # East path at rows 6..11. y = 86: BFS row (y + 8) // 8 = 11 is path,
    # the cart's row (y + 12) >> 3 = 12 is grass.
    act = route(world_obs(field("E"), 230, 86), 1)
    check(act == ACTION_UP,
          f"east edge off the cart's row: line up first (got {act:#x}, want UP)")
    act = route(world_obs(field("E"), 230, 80), 1)
    check(act == ACTION_RIGHT, f"east edge on the cart's row: push out (got {act:#x})")


def main() -> int:
    mirrors()
    confusion()
    vanished()
    edges()
    print(f"[pilot-stall-fixes] {'FAIL' if failures else 'PASS'} "
          f"({len(failures)} failures)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
