#!/usr/bin/env python3
"""The Kiln King (#1480): pipeline art -> src/game/kiln_tiles_gen.h.

The body art is the sprite-eval pipeline's chosen candidate
(gpt-image-2.6-sunburst, Claude judge; configs in the boss lane's artifacts),
64x48, kept as text in assets/kiln/*.txt: '.' floor, '1' brick, '2' outline,
'3' ember yellow. Those are also the BG palette indices (palette 5: 0 the
arena floor shade, 1 brick, 2 outline, 3 ember), so a tile's open pixels
read as floor.

Act IV's cracked kiln (assets/kiln/cracked.txt) and the wreck
(assets/kiln/wreck.txt) are the pipeline's picks of the same subject. Each
of the three is its own upload set into the same tile ids, loaded when the
fight moves on to it.

It is cut into an 8x6 block of 8x8 tiles. The fight's states are the same
art with one rule applied, so they stay the pipeline's drawing:
- door shut: the door's ember bars (inside the door's box) turn to brick;
- chimney smoking: the brick inside a chimney's mouth glows ember;
- chimney choked: the same mouth is filled with dark slag (outline).

Unique tiles are uploaded to VRAM bank 1 at the ids in TILE_IDS (free in the
Ember arena: the fire pools keep 64..71).

usage: python3 scripts/gen_kiln_tiles.py [--check]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src/game/kiln_tiles_gen.h"
BODY = ROOT / "assets/kiln/kiln.txt"
CRACKED = ROOT / "assets/kiln/cracked.txt"
WRECK = ROOT / "assets/kiln/wreck.txt"
W, H = 8, 6                      # tiles
TILE_IDS = list(range(72, 126)) + list(range(28, 64))
# The door's box (x0, y0, x1, y1 px, inclusive) and the cells it covers,
# per set: the cracked kiln's door sits lower.
DOORS = {
    "kiln": ((22, 24, 41, 39), [(x, y) for y in (3, 4) for x in (2, 3, 4, 5)]),
    "kcrack": ((22, 29, 41, 42), [(x, y) for y in (3, 4, 5) for x in (2, 3, 4, 5)]),
    "kwreck": ((0, 0, -1, -1), []),
}
# Chimneys: (left tile, right tile) on row 0, and the mouth's px rows.
CHIMNEYS = [(1, 2), (3, 4), (5, 6)]
MOUTH_ROWS = (1, 2)


def load(path):
    rows = path.read_text().split()
    assert len(rows) == H * 8 and all(len(r) == W * 8 for r in rows), path
    return [list(r) for r in rows]


def variant(art, fn):
    g = [r[:] for r in art]
    fn(g)
    return g


def door_shut(g, box):
    x0, y0, x1, y1 = box
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if g[y][x] == "3":
                g[y][x] = "1"


def mouth(g, k, to):
    a, b = CHIMNEYS[k]
    for y in MOUTH_ROWS:
        for x in range(a * 8, b * 8 + 8):
            if g[y][x] == "1":
                g[y][x] = to


def tile(g, tx, ty):
    return tuple("".join(g[ty * 8 + y][tx * 8:tx * 8 + 8]) for y in range(8))


def encode(t):
    out = []
    for row in t:
        lo = hi = 0
        for x, c in enumerate(row):
            v = 0 if c == "." else int(c)
            lo |= (v & 1) << (7 - x)
            hi |= ((v >> 1) & 1) << (7 - x)
        out += [lo, hi]
    return out


def tileset(prefix, art, chimneys):
    """One upload set: the art's 8x6 map, its door-shut tiles and (standing
    kiln only) the chimney smoke and choke tiles. Blank tiles map to 0xFF
    (the floor shows through)."""
    tiles, ids = [], {}
    blank = tuple("." * 8 for _ in range(8))

    def tid(t):
        if t == blank:
            return 0xFF
        if t not in ids:
            assert len(tiles) < len(TILE_IDS), f"{prefix}: out of bank-1 tile ids"
            ids[t] = TILE_IDS[len(tiles)]
            tiles.append(t)
        return ids[t]

    out = {}
    out["map"] = [tid(tile(art, x, y)) for y in range(H) for x in range(W)]
    box, cells = DOORS[prefix]
    if cells:
        shut = variant(art, lambda g: door_shut(g, box))
        out["door_cells"] = [y * W + x for x, y in cells]
        out["door_shut"] = [tid(tile(shut, x, y)) for x, y in cells]
    if chimneys:
        smoke, choke = [], []
        for k, (a, b) in enumerate(CHIMNEYS):
            sm = variant(art, lambda g: mouth(g, k, "3"))
            ch = variant(art, lambda g: mouth(g, k, "2"))
            smoke += [tid(tile(sm, a, 0)), tid(tile(sm, b, 0))]
            choke += [tid(tile(ch, a, 0)), tid(tile(ch, b, 0))]
        out["smoke"], out["choke"] = smoke, choke
    data = [b for t in tiles for b in encode(t)]
    runs, start = [], 0
    for i in range(1, len(tiles) + 1):
        if i == len(tiles) or TILE_IDS[i] != TILE_IDS[i - 1] + 1:
            runs += [TILE_IDS[start], i - start]
            start = i
    text = f"#define {prefix.upper()}_TILES {len(tiles)}\n#define {prefix.upper()}_RUNS {len(runs) // 2}\n"
    text += arr(f"{prefix}_tiles", data) + arr(f"{prefix}_runs", runs, 2)
    for k, v in out.items():
        text += arr(f"{prefix}_{k}", v, 8)
    return text


def arr(name, vals, per=16):
    hexa = name.endswith("tiles")
    body = ",\n    ".join(", ".join(f"0x{v:02X}" if hexa else str(v) for v in vals[i:i + per])
                          for i in range(0, len(vals), per))
    return f"static const u8 {name}[{len(vals)}] = {{\n    {body}\n}};\n"


def build():
    return ("// Generated by scripts/gen_kiln_tiles.py (#1480). Do not edit.\n"
            "// Included only by kiln.c. Each set is uploaded to the same ids.\n"
            + tileset("kiln", load(BODY), True)
            + tileset("kcrack", load(CRACKED), False)
            + tileset("kwreck", load(WRECK), False))


def main():
    text = build()
    if "--check" in sys.argv:
        if OUT.read_text() != text:
            sys.exit("kiln tiles are stale: run scripts/gen_kiln_tiles.py")
        print("kiln tiles up to date")
        return
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
