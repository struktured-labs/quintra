#!/usr/bin/env python3
"""qa_sweep's enemy_in_wall detector reads a hole as open under a hoverer (#1461).

lane3's QA pass on main 241255f67 (#1460) flagged a Fold Star (kind 11) "in
a wall" in stage-6 court room 124 (normal-vespine-s6-entry-seed5eed0001,
frame 4750). Its hitbox centre held still 120 frames on tile (20, 10), a
BGT_VOID (0) hole of the fading-floor event, with floor all round; the star
drifts around that hole for the whole run. A hovering body over a hole is
not in a wall.

Synthetic, no ROM. enemy_wall_step is fed the same pose for
ENEMY_WALL_FRAMES frames, in a 248x248 wide court and a 20x17 room:

  * a Fold Star over BGT_VOID, and over BGT_PIT: no flag (both rooms);
  * a Flutterbat over BGT_VOID in a compact room: no flag;
  * a Fold Star over brick wall (2): still flagged (both rooms);
  * a ground walker over a pit, the Facet Ram (33) in a wide court and the
    Hornet (2) in a compact room: still flagged (#1415: a monster never
    walks onto one; the Hornet walks by the hero's rule);
  * a body that does not hover (kind 4) over BGT_VOID in a compact room:
    still flagged.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402

FLOOR, WALL, VOID, PIT, PILLAR = 1, 2, 0, 5, 21
CINDER_HOPPER = 45
FOLD_STAR, FLUTTERBAT, FACET_RAM, PLAIN, HORNET = 11, 12, 33, 4, 2
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def flags(kind: int, tile: int, wide: bool, pattern: int = 0) -> bool:
    """Hold one body on ``tile`` for ENEMY_WALL_FRAMES frames; True when the
    detector names it."""
    if wide:
        tw = th = 31
        world = [FLOOR] * (tw * th)
        # Room 124: the hole at (20, 10); the star's 6x6 box at (161, 81).
        # A ground walker's feet probes (x+2/8/13, y+8/15) land in row 10,
        # columns 20-21, so cover (20..21, 10..11).
        for cx in (20, 21):
            for cy in (10, 11):
                world[cy * tw + cx] = tile
        obs = {"tiles": [FLOOR] * (20 * 17), "world_tiles": world,
               "world_width": 248, "world_height": 248, "world_mode": False}
        h = {"kind": kind, "x": 161, "y": 81, "hitbox": 0x66, "slot": 3,
             "on_screen": True}
        if kind in (FACET_RAM, CINDER_HOPPER):
            h.update(x=160, y=72, hitbox=0)
    else:
        tiles = [FLOOR] * (20 * 17)
        tiles[9 * 20 + 9] = tile           # (x + 8) // 8 at (64, 64)
        obs = {"tiles": tiles, "world_mode": False}
        h = {"kind": kind, "x": 64, "y": 64, "hitbox": 0, "slot": 3}
    h["pattern"] = pattern
    counts: dict = {}
    poses: dict = {}
    hit = None
    for _ in range(qa_sweep.ENEMY_WALL_FRAMES + 5):
        hit = qa_sweep.enemy_wall_step(counts, poses, obs, h) if hit is None else hit
    return hit is not None


def main() -> int:
    for wide in (True, False):
        room = "wide court" if wide else "compact room"
        check(not flags(CINDER_HOPPER, PILLAR, wide, pattern=2),
              f"{room}: a Hopper paused mid-leap above a pillar is clear")
        check(flags(CINDER_HOPPER, PILLAR, wide, pattern=3),
              f"{room}: a Hopper recovering inside a pillar is flagged")
        check(not flags(FOLD_STAR, VOID, wide),
              f"{room}: a Fold Star over a fading-floor hole is not in a wall")
        check(not flags(FOLD_STAR, PIT, wide),
              f"{room}: a Fold Star over a pit is not in a wall")
        check(flags(FOLD_STAR, WALL, wide),
              f"{room}: a Fold Star held on brick wall is still in a wall")
    check(not flags(FLUTTERBAT, VOID, False),
          "compact room: a Flutterbat over a hole is not in a wall")
    check(flags(FACET_RAM, PIT, True),
          "wide court: a ground walker standing on a pit is still flagged")
    check(flags(HORNET, PIT, False),
          "compact room: a Hornet (a ground walker, for all its flyer note) on a "
          "pit is still flagged")
    check(flags(PLAIN, VOID, False),
          "compact room: a body that does not hover, over a hole, is still flagged")
    print(f"{'FAIL' if failures else 'PASS'} test_qa_sweep_enemy_hover_hole "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
