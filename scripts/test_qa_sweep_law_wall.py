#!/usr/bin/env python3
"""qa_sweep's enemy_in_wall judges ground walkers by the game's feet rule (#1097).

lane5's stage 1-3 sweep (seed 0x5EEDBEEF) named 14 bodies "in a wall": a Blue
Crawler or Gloam Leech held at (216, 40), anchor 8 of
procgen_place_wide_enemies, in Prism-law wide courts. The law lays a crystal
row at y = 5, x = 21-27. Ground walkers are placed and moved by the hero's
rule (room_player_position_clear): feet rows y+8 and y+15 walkable, body rows
y and y+7 not a pillar or block, at x+2/8/13. At (216, 40) the feet are on
row 6 (floor) and only the sprite's top overlaps the crystal: a legal 3/4-view
pose. The hitbox-centre test read (27, 5), crystal.

Synthetic, no ROM. In a 31x31 court with that crystal row:

  * a Blue Crawler (kind 0) and a Gloam Leech (13) held at (216, 40) are not
    named;
  * a crawler whose feet stand on the crystal, (216, 32), is named (tile 22);
  * a non-walker (Sentry, kind 10) keeps the hitbox-centre rule: held on the
    crystal it is named;
  * #1059 stays caught: a Rift Ooze fragment (kind 0, 6x6) frozen in a hedge
    pillar (tile 21) is named, and one a tile clear of it (a pose the game
    allows) is not;
  * a moving body is never named.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402

W = 31
CRYSTAL, HEDGE = 22, 21
LIMIT = qa_sweep.ENEMY_WALL_FRAMES
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def court(paint):
    world = [1] * (W * W)
    for (tx, ty), t in paint.items():
        world[ty * W + tx] = t
    return {"world_width": 248, "world_height": 248, "world_mode": False,
            "tiles": [1] * (20 * 17), "world_tiles": world}


def named(obs, body, frames=LIMIT + 10, move=False):
    counts, poses, hits = {}, {}, []
    for f in range(frames):
        if move:
            body = {**body, "x": body["x"] + (f % 2)}
        t = qa_sweep.enemy_wall_step(counts, poses, obs, body)
        if t is not None:
            hits.append((f, t))
    return hits


def main() -> int:
    law = court({(x, 5): CRYSTAL for x in range(21, 28)})
    crawler = {"slot": 3, "kind": 0, "x": 216, "y": 40, "hitbox": 0x66}
    print("[qa-law-wall] ground walkers in front of a law crystal row (#1097)")
    check(named(law, crawler) == [],
          "a Blue Crawler at anchor (216, 40), feet on floor, is not named")
    check(named(law, {**crawler, "kind": 13}) == [],
          "a Gloam Leech in the same pose is not named")
    check(named(law, {**crawler, "y": 32}) == [(LIMIT, CRYSTAL)],
          "a crawler whose feet stand on the crystal is named (tile 22)")
    sentry = {"slot": 2, "kind": 10, "x": 216, "y": 40, "hitbox": 0x66}
    check(named(law, sentry) == [(LIMIT, CRYSTAL)],
          "a Sentry (not a ground walker) held on the crystal keeps the "
          "hitbox-centre rule and is named")
    check(named(law, {**crawler, "y": 32}, move=True) == [],
          "a moving body is not named")

    print("[qa-law-wall] #1059 still caught")
    hedge = court({(28, 4): HEDGE})
    frag = {"slot": 16, "kind": 0, "x": 224, "y": 32, "hitbox": 0x66}
    check(named(hedge, frag) == [(LIMIT, HEDGE)],
          "a fragment frozen in a hedge pillar is named (tile 21)")
    check(named(hedge, {**frag, "x": 208}) == [],
          "a fragment a tile clear of the pillar is not")
    if failures:
        print(f"[qa-law-wall] FAIL {len(failures)}")
        return 1
    print("[qa-law-wall] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
