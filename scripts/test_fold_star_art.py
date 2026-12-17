#!/usr/bin/env python3
"""The Folding Star's bloom and laser cells are floor with a tendril on it (#1291).

Before #1291 the cells borrowed the Mire Heart root atlas on the wall and
crystal palettes, so a ghost cell showed as a black square and a hot vein as
a thin line cut into dark wedges. render/fold_art.c now composes slots 55-59
over the room's floor tile and the stamps keep the floor palette. This pins:

  * static: on every stage floor ramp (and the boss arena ramp) colour 0 is
    darker than colour 1, which is darker than colour 3, the order the
    tendril art is drawn in (dark body, dim bead, bright glint);
  * live ROM, an N=3 star planted in the opening room: once the bloom shows a
    hot cell, VRAM tiles 55-59 equal the floor tile composed with masks this
    test derives from the hit bands on its own -- the dark-and-bright body of
    a diagonal vein is exactly |x - y| <= 1 (or |x + y - 7| <= 1), of a laser
    lane exactly rows or columns 2..5 -- and every fold cell on the BG map
    uses the floor palette (BGPAL_FLOOR, 0).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import test_fold_star_depth as D  # noqa: E402

SLOT0 = 55                       # BGT_COLOSSUS_VOID
BGT_FLOOR = 1
BGPAL_FLOOR = 0
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


# ---- static: floor ramp order ------------------------------------------------

def lum(c):
    r, g, b = c & 31, (c >> 5) & 31, (c >> 10) & 31
    return 0.299 * r + 0.587 * g + 0.114 * b


def floor_ramps():
    # #1465: the table is STAGE_PAL_INIT in stages.h (stage_pal.c holds it).
    src = (ROOT / "src/generated/stages.h").read_text()
    body = src.split("#define STAGE_PAL_INIT {", 1)[1].split("\n}", 1)[0]
    body = body.replace("\\", "")
    stages = re.findall(r"/\* (\d+) [^*]*\*/\s*\{\s*\{([^}]*)\}", body)
    out = [(f"stage {int(n) + 1}", [int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", vals)])
           for n, vals in stages]
    pal = (ROOT / "src/render/palette.c").read_text()
    arena = pal.split("boss_arena_floor_palette[4] = {", 1)[1].split("};", 1)[0]
    words = []
    for r, g, b in re.findall(r"BGR555\((\d+),\s*(\d+),\s*(\d+)\)", arena):
        words.append(int(r) | (int(g) << 5) | (int(b) << 10))
    out.append(("boss arena", words))
    return out


def check_ramps():
    ramps = floor_ramps()
    check(len(ramps) == 10 and all(len(w) == 4 for _, w in ramps),
          f"parsed 9 stage floor ramps and the arena ramp ({len(ramps)} found)")
    for name, w in ramps:
        l0, l1, l3 = lum(w[0]), lum(w[1]), lum(w[3])
        check(l0 < l1 < l3, f"{name}: floor colour 0 < 1 < 3 in brightness "
              f"({l0:.1f} {l1:.1f} {l3:.1f})")


# ---- live: VRAM tiles and attributes ----------------------------------------

def band_grids():
    """The five tiles as colour grids ('.' keeps the floor), from the hit bands."""
    def grid(f):
        return ["".join(f(x, y) for x in range(8)) for y in range(8)]

    def lane(v):          # body rows/cols 2..5: bright 3..4, dark 2 and 5
        return "3" if v in (3, 4) else "0" if v in (2, 5) else "1" if v in (1, 6) else "."

    def diag(d):          # body |d| <= 1: bright centre, dark sides
        return "3" if d == 0 else "0" if d == 1 else "1" if d == 2 else "."

    ghost = ["........", "........", "...11...", "..1111..",
             "..1111..", "...11...", "........", "........"]
    return [ghost,
            grid(lambda x, y: lane(y)), grid(lambda x, y: lane(x)),
            grid(lambda x, y: diag(abs(x - y))), grid(lambda x, y: diag(abs(x + y - 7)))]


def compose(floor, g):
    out = []
    for y in range(8):
        lo, hi = floor[y * 2], floor[y * 2 + 1]
        for x in range(8):
            bit = 0x80 >> x
            c = g[y][x]
            if c == ".":
                continue
            v = int(c)
            lo = (lo & ~bit) | (bit if v & 1 else 0)
            hi = (hi & ~bit) | (bit if v & 2 else 0)
        out += [lo & 0xFF, hi & 0xFF]
    return out


def tile_bytes(pb, t):
    lcdc = pb.memory[0xFF40]
    base = 0x8000 + t * 16 if lcdc & 0x10 else 0x9000 + ((t ^ 0x80) - 0x80) * 16
    return [pb.memory[0, base + i] for i in range(16)]


def check_band_geometry(grids):
    body = lambda g, x, y: g[y][x] in "03"   # noqa: E731
    _, ew, ns, d3, d4 = grids
    check(all(body(ew, x, y) == (2 <= y <= 5) for x in range(8) for y in range(8))
          and all(body(ns, x, y) == (2 <= x <= 5) for x in range(8) for y in range(8)),
          "laser lane bodies are exactly rows / columns 2..5 (fold_laser.c hit lane)")
    check(all(body(d3, x, y) == (abs(x - y) <= 1) for x in range(8) for y in range(8))
          and all(body(d4, x, y) == (abs(x + y - 7) <= 1) for x in range(8) for y in range(8)),
          "diagonal vein bodies are exactly the on_vein band |x -/+ y| <= 1")


def check_live(grids):
    pb = D.start_run()
    try:
        D.clear_entities(pb)
        rs = D.RS
        pb.memory[rs + D.RS_BOSSES] = 5               # stage 6: N=3
        pb.memory[rs + D.RS_DIFFICULTY] = 0
        hx, hy = D.hero_xy(pb)
        D.plant_star(pb, 0, ((hx + 56) // 8) * 8, ((hy - 8) // 8) * 8, clock=2, state=0)
        pb.memory[D.EN + 14] = 255
        lcdc = pb.memory[0xFF40]
        mapbase = 0x9C00 if lcdc & 0x08 else 0x9800
        seen = None
        for _ in range(240):
            pb.memory[D.PL + 15] = 60                  # hero i-frames
            pb.tick()
            cells = [(i, pb.memory[0, mapbase + i]) for i in range(1024)
                     if SLOT0 + 1 <= pb.memory[0, mapbase + i] <= SLOT0 + 4]
            if len(cells) >= 4:
                seen = cells
                break
        check(seen is not None, "the planted star's bloom stamps hot cells on the BG map")
        if seen is None:
            return
        floor = tile_bytes(pb, BGT_FLOOR)
        names = ["ghost", "E-W lane", "N-S lane", "NW-SE vein", "NE-SW vein"]
        for k, g in enumerate(grids):
            got, want = tile_bytes(pb, SLOT0 + k), compose(floor, g)
            check(got == want, f"tile {SLOT0 + k} ({names[k]}) is the floor tile with "
                  f"the band art composed on it")
        fold = [i for i in range(1024) if SLOT0 <= pb.memory[0, mapbase + i] <= SLOT0 + 4]
        attrs = sorted({pb.memory[1, mapbase + i] for i in fold})
        check(attrs == [BGPAL_FLOOR], f"all {len(fold)} fold cells use the floor palette "
              f"with no flip or bank bit (attrs seen {attrs})")
    finally:
        pb.stop(save=False)


def main() -> int:
    check_ramps()
    grids = band_grids()
    check_band_geometry(grids)
    check_live(grids)
    if FAIL:
        print(f"[fold-star-art] FAIL {len(FAIL)} check(s)")
        return 1
    print("[fold-star-art] PASS the bloom and laser cells are floor with a tendril on it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
