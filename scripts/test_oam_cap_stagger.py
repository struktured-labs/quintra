#!/usr/bin/env python3
"""#1263: the line cap counts a large-boss grid whose rows are staggered.

grid_fix (oam_cap.c) turns a large body's per-OBJ band charge into w on
every other band over its span. It used to undo each row's charge from the
row's first cell alone ("a row shares one y"). The stage-9 Colossus (a 4x4
body, oam_cap_boss_lo..hi) staggers its bottom row: lane6's qa114 sweep has
it at y 80/81, bands 9 and 10. The undo took 4 off band 9 where 2 were
charged, so the pair (8, 9) read 9 while line 60 held 11 (the hero, the
body's third row, FX and shots), and the cap hid nothing.

oam_cap_apply on planted lines (test_oam_cap_pack's hooks), SCENE_BUILDS
builds each, on qa114's geometry (picsean s9 seed 1a2b3c4d, frame 687):
the hero (0..3), the bar (4..7), two tagged FX (8, 9), the 4x4 body (10..25:
rows y 53, 63, 71, then the bottom row), three shots (26..28). Screen line
60 holds 11: hero 0/1, body 18..21, FX 8/9, the shots.
  stagger11  the bottom row at y 80/81, as drawn;
  flat11     the bottom row at y 80 (the case that already worked): the
             control that the scene is a real 11 the cap handles.
  packed11   Duskharrow with the hem in four skipped slots (#1495).
Every build: no line over 10, and the hero and the body never hidden.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_cap_stagger.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_oam_cap_bar import (  # noqa: E402
    BAR, BAR_OAM, BAR_ON, BAR_X, C_END, C_LIMIT, CINDER, GEN_LO, HERO, HIGH, LB_BASE,
    LB_INDEX, LB_ROWS, SCENE_BUILDS, at, cells, scene_run)
from test_oam_cap_pack import BOSS_HI, BOSS_LO, FX, SHOT  # noqa: E402

STATE = {CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 26, HIGH: 40, BAR_ON: 12, BAR_OAM: 4,
         LB_INDEX: 255, LB_BASE: 255, LB_ROWS: 0, BOSS_LO: 10, BOSS_HI: 26}
BODY_X = (69, 79, 87, 97)


def body(stagger: int) -> dict:
    """The stage-9 4x4 body at OAM 10..25; its bottom row's odd cells sit
    `stagger` lines lower."""
    out = {}
    for r, y in enumerate((53, 63, 71, 80)):
        for c, x in enumerate(BODY_X):
            out[10 + r * 4 + c] = (y + (stagger if r == 3 and c & 1 else 0), x,
                                   40 + r * 4 + c, 0x06)
    return out


def scene(stagger: int) -> dict:
    return dict(state=STATE,
                cells=cells(at((0, 1), HERO, 80, 76), at((2, 3), HERO, 80, 84),
                            at(range(4, 8), BAR, BAR_X, 18), at((8, 9), FX, 64, 72, 32),
                            body(stagger), {26: (70, 105, *SHOT), 27: (74, 120, *SHOT),
                                            28: (75, 130, *SHOT)}),
                keep=(0, 1, 2, 3, *range(10, 26)), bar_lo=4)


def line_count(cs: dict, line: int) -> int:
    return sum(1 for y, *_ in cs.values() if y - 16 <= line <= y - 9)


def packed_dusk() -> dict:
    """Wolfkin, stage 6 sanctuary seed 3, frame 911. The four hem cells
    replace blanks at indices 0, 3, 4 and 8 of the body (dusk_draw.c).
    Line 79 crosses the hem, both hero cells, three shots and two FX."""
    packed = (19, 1, 2, 18, 17, 5, 6, 7, 16, 9, 10, 11, 12, 13, 14, 15)
    cloak = {8 + i: (57 + 8 * (cell // 4), 80 + 8 * (cell % 4), 40 + cell, 0x0C)
             for i, cell in enumerate(packed)}
    return dict(state={**STATE, GEN_LO: 8, BOSS_LO: 8, BOSS_HI: 24, HIGH: 34},
                cells=cells(at((0, 1), HERO, 90, 92), at((2, 3), HERO, 90, 100),
                            at(range(4, 8), BAR, BAR_X, 18), cloak,
                            at(range(24, 27), SHOT, 65, 95),
                            {30: (94, 92, *FX), 33: (89, 94, *FX)}),
                keep=tuple(range(24)), bar_lo=4)


SCENES = {"stagger11": scene(1), "flat11": scene(0), "packed11": packed_dusk()}


def main() -> int:
    from test_performance import boot_room
    pb = boot_room()
    fails = []
    for name, sc in SCENES.items():
        true = max(line_count(sc["cells"], line) for line in range(144))
        if true != 11:
            fails.append(f"{name}: the planted scene holds {true} on its worst line, not 11")
        r = scene_run(sc, pb)
        print(f"[oam-cap-stagger] {name}: {r['builds']} builds, worst line {r['worst']}, "
              f"kept cells hidden {r['kept_hidden']}")
        if r["builds"] < SCENE_BUILDS:
            fails.append(f"{name}: only {r['builds']} capped builds ran")
        if r["worst"] > 10:
            fails.append(f"{name}: a build kept {r['worst']} OBJs on a line")
        if r["kept_hidden"]:
            fails.append(f"{name}: the hero or the body was hidden {r['kept_hidden']} times")
    pb.stop(save=False)
    if fails:
        print("[oam-cap-stagger] FAIL", fails)
        return 1
    print("[oam-cap-stagger] PASS a staggered Colossus row is counted by its own bands")
    return 0


if __name__ == "__main__":
    sys.exit(main())
