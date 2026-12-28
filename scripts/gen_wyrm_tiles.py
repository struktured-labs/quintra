#!/usr/bin/env python3
"""The Frost Wyrm (#1505): pipeline art -> src/game/frost_wyrm_tiles_gen.h.

The body art is the sprite-eval pipeline's chosen candidate
(gpt-image-2.6-sunburst; configs in the boss lane's artifacts), 80x48, kept
as text in assets/wyrm/*.txt: '.' floor, '1' ice, '2' outline, '3' frost
white. Those are also the BG palette indices (palette 5: 0 the arena floor
shade, 1 ice, 2 outline, 3 frost), so a tile's open pixels read as floor.

Act IV's cracked wyrm (assets/wyrm/cracked.txt) and the wreck
(assets/wyrm/wreck.txt) are the pipeline's picks of the same subject. Each of
the three is its own upload set into the same tile ids, loaded when the
fight moves on to it.

It is cut into a 10x6 block of 8x8 tiles. The fight's states are the same
art with one rule applied, so they stay the pipeline's drawing:
- inhale: the ice inside the jaw (THROAT) turns frost white, an open throat;
- the head's cells (HEAD_CELLS) use palette 6, which glows when it is open.
Its two eyes are cut out as 8x8 OBJ tiles for the whiteout (Act III), where
the body is gone and only the eyes glide under the ice.

His frost limbs (#1904, assets/wyrm/limb-*.txt: rest, spread, slam) are 24x40
each, drawn for his right side; the left one is the hardware's mirror. Their
shoulders are part of the standing body's art. They have their own header and
the ids in LIMB_IDS.

Unique tiles are uploaded to VRAM bank 1 at the ids in TILE_IDS (free in the
Frost arena once the old spider's OBJ art no longer loads; the rime patches
keep 64..71).

usage: python3 scripts/gen_wyrm_tiles.py [--check]
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src/game/frost_wyrm_tiles_gen.h"
BODY = ROOT / "assets/wyrm/wyrm.txt"
CRACKED = ROOT / "assets/wyrm/cracked.txt"
WRECK = ROOT / "assets/wyrm/wreck.txt"
W, H = 10, 6                     # tiles
TILE_IDS = list(range(72, 128))
LIMB_IDS = list(range(28, 64))
LIMBS_OUT = ROOT / "src/game/wyrm_limbs_gen.h"
LIMB_W, LIMB_H = 3, 5            # tiles
CLAWS_OUT = ROOT / "src/game/wyrm_claws_gen.h"
CLAW_RX, CLAW_RY = 64, 30        # px, the oval round him
# The jaw (x0, y0, x1, y1 px, inclusive): ice here turns white on the inhale.
THROAT = {"wyrm": (31, 40, 50, 44), "wcrack": (31, 40, 50, 44)}
# The head's cells (tile x, y): palette 6, the open window's glow.
HEAD_CELLS = [(x, y) for y in (3, 4, 5) for x in (3, 4, 5, 6)]
# The eyes (top-left px, in the standing art): 8x8 OBJ tiles.
EYES = [(29, 28), (43, 28)]


def load(path):
    rows = path.read_text().split()
    assert len(rows) == H * 8 and all(len(r) == W * 8 for r in rows), path
    return [list(r) for r in rows]


def variant(art, fn):
    g = [r[:] for r in art]
    fn(g)
    return g


def throat_open(g, box):
    x0, y0, x1, y1 = box
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if g[y][x] == "1":
                g[y][x] = "3"


def tile(g, tx, ty):
    return tuple("".join(g[ty * 8 + y][tx * 8:tx * 8 + 8]) for y in range(8))


# The wreck lies in the arena floor's palette, whose main shade is 2 and whose
# darkest is 0: its open pixels and its outline trade places (#1842).
IN_FLOOR = str.maketrans(".2", "2.")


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


def arr(name, vals, per=16):
    hexa = name.endswith("tiles") or name.endswith("obj")
    body = ",\n    ".join(", ".join(f"0x{v:02X}" if hexa else str(v) for v in vals[i:i + per])
                          for i in range(0, len(vals), per))
    return f"static const u8 {name}[{len(vals)}] = {{\n    {body}\n}};\n"


def tileset(prefix, art):
    """One upload set: the art's 10x6 map and (standing and cracked) the
    inhale's throat tiles. Blank tiles map to 0xFF (the floor shows)."""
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

    out = {"map": [tid(tile(art, x, y)) for y in range(H) for x in range(W)]}
    if prefix in THROAT:
        x0, y0, x1, y1 = THROAT[prefix]
        cells = [(x, y) for y in range(y0 // 8, y1 // 8 + 1) for x in range(x0 // 8, x1 // 8 + 1)]
        inhale = variant(art, lambda g: throat_open(g, THROAT[prefix]))
        out["throat_cells"] = [y * W + x for x, y in cells]
        out["throat"] = [tid(tile(inhale, x, y)) for x, y in cells]
    data = [b for t in tiles for b in encode(
        [r.translate(IN_FLOOR) for r in t] if prefix == "wwreck" else t)]
    runs, start = [], 0
    for i in range(1, len(tiles) + 1):
        if i == len(tiles) or TILE_IDS[i] != TILE_IDS[i - 1] + 1:
            runs += [TILE_IDS[start], i - start]
            start = i
    text = (f"#define {prefix.upper()}_TILES {len(tiles)}\n"
            f"#define {prefix.upper()}_RUNS {len(runs) // 2}\n")
    text += arr(f"{prefix}_tiles", data) + arr(f"{prefix}_runs", runs, 2)
    for k, v in out.items():
        text += arr(f"{prefix}_{k}", v, 10)
    return text


def eyes(art):
    data = []
    for x0, y0 in EYES:
        t = tuple("".join(art[y0 + y][x0:x0 + 8]) for y in range(8))
        data += encode(t)
    return arr("wyrm_eye_obj", data)


def build():
    body = load(BODY)
    head = [y * W + x for x, y in HEAD_CELLS]
    return ("// Generated by scripts/gen_wyrm_tiles.py (#1505). Do not edit.\n"
            "// Included only by frost_wyrm.c. Each set is uploaded to the same ids.\n"
            + tileset("wyrm", body)
            + tileset("wcrack", load(CRACKED))
            + tileset("wwreck", load(WRECK))
            + arr("wyrm_head_cells", head, 12)
            + eyes(body))


def build_limbs():
    ids, cells = {}, []
    for pose in ("rest", "spread", "slam"):
        rows = (ROOT / f"assets/wyrm/limb-{pose}.txt").read_text().split()
        assert len(rows) == LIMB_H * 8 and all(len(r) == LIMB_W * 8 for r in rows), pose
        for y in range(LIMB_H):
            for x in range(LIMB_W):
                t = tile(rows, x, y)
                if all(r == "." * 8 for r in t):
                    cells.append(0xFF)
                    continue
                if t not in ids:
                    assert len(ids) < len(LIMB_IDS), "out of limb tile ids"
                    ids[t] = LIMB_IDS[len(ids)]
                cells.append(ids[t])
    return ("// Generated by scripts/gen_wyrm_tiles.py (#1904). Do not edit.\n"
            "// Included only by wyrm_limbs.c. Poses in LIMB_* order, row by row.\n"
            f"#define LIMB_TILE0 {LIMB_IDS[0]}\n#define LIMB_TILES {len(ids)}\n"
            + arr("limb_tiles", [b for t in ids for b in encode(t)])
            + arr("limb_map", cells, LIMB_W * LIMB_H))


def build_claws():
    """The torn-off claw as 16x16 OBJ (tl, tr, bl, br), and the claws' oval."""
    rows = (ROOT / "assets/wyrm/claw.txt").read_text().split()
    assert len(rows) == 16 and all(len(r) == 16 for r in rows)
    data = [b for ty in (0, 1) for tx in (0, 1) for b in encode(tile(rows, tx, ty))]
    turn = [2 * math.pi * i / 128 for i in range(128)]
    text = ("// Generated by scripts/gen_wyrm_tiles.py (#1904). Do not edit.\n"
            "// Included only by wyrm_claws.c.\n" + arr("claw_tiles", data))
    for name, r, fn in (("claw_ox", CLAW_RX, math.cos), ("claw_oy", CLAW_RY, math.sin)):
        text += arr(name, [round(r * fn(a)) for a in turn]).replace("const u8", "const i8")
    return text


def main():
    for out, text in ((OUT, build()), (LIMBS_OUT, build_limbs()), (CLAWS_OUT, build_claws())):
        if "--check" in sys.argv:
            if out.read_text() != text:
                sys.exit("wyrm tiles are stale: run scripts/gen_wyrm_tiles.py")
            print(f"{out.name} up to date")
        else:
            out.write_text(text)
            print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
