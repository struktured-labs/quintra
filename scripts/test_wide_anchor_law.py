#!/usr/bin/env python3
"""No wide-court spawn anchor stands on the Dungeon Law's walls (#2037).

procgen_place_wide_enemies (procgen_spawn.c) puts every body of a 31x31
dungeon court on one of twenty anchors. The Dungeon Law (dungeon_law.c) then
lays two walls of crystal, spikes or stone: row 5, x 21..27, and column 26,
y 24..29, each with a two-tile gap that moves with the Law's state.

Anchors 7 and 8 used to stand at y = 40, on row 5. A body there no longer
fitted once the wall went down, and place_wide_enemy_clear moved it to the
nearest clear cell, one tile up: into the side hall's alcove (rows 3-4).
With the gap at x 25-26 and the Inner district's pillar pair at (24-25, 4),
that alcove opens to the court only through an 8px slit. A Fold Star (6x6
hitbox) fits in it and never comes out, and no lane reaches it: on Easy,
seed 1, the pilot's Sauran stood under one in sealed stage-9 room 212 for
36,000+ frames.

This reads both C files and checks, for every anchor, the cells each of the
game's spawn rules samples (enemy_spawn_position_clear):

  * a small body (hitbox under 10 px): corners (x+1, y+1) to (x+6, y+6);
  * a large body or a Flutterbat: corners (x+1, y+1) to (x+14, y+14);
  * a ground walker (the hero's rule): body rows y and y+7, feet rows y+8
    and y+15, at x+2, x+8 and x+13.

None of them may land on a Law cell in either state (gap cells count: the
gap moves). It fails on the old table (anchors 7 and 8 on row 5).

  python3 scripts/test_wide_anchor_law.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPAWN = (ROOT / "src/game/procgen_spawn.c").read_text()
LAW = (ROOT / "src/game/dungeon_law.c").read_text()
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def table(name: str) -> list[int]:
    m = re.search(rf"static const u8 {name}\[20\] = \{{([^}}]*)\}};", SPAWN)
    assert m, f"{name} not found in procgen_spawn.c"
    return [int(v) for v in re.findall(r"\d+", m.group(1))]


def law_cells() -> set[tuple[int, int]]:
    """The two walls, read from law_apply_room's loops."""
    row = re.search(r"for \(x = (\d+); x <= (\d+); \+\+x\)\s*"
                    r"law_set\(x, (\d+),", LAW)
    col = re.search(r"for \(y = (\d+); y <= (\d+); \+\+y\)\s*"
                    r"law_set\((\d+), y,", LAW)
    assert row and col, "the Law's wall loops moved: update this test"
    x0, x1, y = map(int, row.groups())
    y0, y1, x = map(int, col.groups())
    return ({(tx, y) for tx in range(x0, x1 + 1)}
            | {(x, ty) for ty in range(y0, y1 + 1)})


def samples(x: int, y: int) -> dict[str, list[tuple[int, int]]]:
    def corners(ext):
        return [(x + 1, y + 1), (x + ext, y + 1),
                (x + 1, y + ext), (x + ext, y + ext)]
    walker = [(x + dx, y + dy) for dx in (2, 8, 13) for dy in (0, 7, 8, 15)]
    return {"small body": corners(6), "large body": corners(14),
            "ground walker": walker}


def main() -> None:
    xs, ys = table("spawn_x"), table("spawn_y")
    check(len(xs) == len(ys) == 20, "twenty anchors")
    law = law_cells()
    check((22, 5) in law and (26, 24) in law,
          f"the Law's walls read from dungeon_law.c ({len(law)} cells)")
    for i, (x, y) in enumerate(zip(xs, ys)):
        for rule, pts in samples(x, y).items():
            hit = sorted({(px // 8, py // 8) for px, py in pts} & law)
            check(not hit, f"anchor {i} ({x}, {y}), {rule}: clear of the Law"
                  + (f" (on {hit})" if hit else ""))
    # The body boxes of two anchors never overlap (the table's own promise),
    # so moving 7 and 8 down could not stack them on 5 and 6.
    boxes = [(x, y, x + 16, y + 16) for x, y in zip(xs, ys)]
    overlaps = [(i, j) for i in range(20) for j in range(i + 1, 20)
                if boxes[i][0] < boxes[j][2] and boxes[j][0] < boxes[i][2]
                and boxes[i][1] < boxes[j][3] and boxes[j][1] < boxes[i][3]]
    check(not overlaps, f"no two anchors' 16x16 bodies overlap {overlaps or ''}")
    if failures:
        sys.exit(f"FAIL: {len(failures)} check(s)")
    print("PASS: every wide-court anchor stands clear of the Dungeon Law")


if __name__ == "__main__":
    main()
