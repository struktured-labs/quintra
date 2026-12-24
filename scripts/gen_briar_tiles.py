#!/usr/bin/env python3
"""Briar Crown (#1467) hand-made 8x8 BG tiles -> src/game/briar_tiles_gen.h.

Bud tiles use the hedge's BG palette 6 (0 obsidian, 1 deep green, 2 emerald,
3 gold; #1726, was purple and magenta), as the plates in
render/serpent_body.c do. Dead
bramble tiles use the floor palette (BGPAL_FLOOR; Verdant: 0 darkest green,
1 floor, 2 light, 3 pale): dry twigs lying on the floor, for withered hedge
cells and the wreck. All of them load into VRAM bank 1 (briar_crown.h).

The wreck crown (#1443) is the shut crown (#1726, assets/briar/
crown_shut_rd.png, Retro Diffusion rd_core__default) toppled on its side
with its eyes crossed out: assets/briar/wreck.png, 32x24 in its colours. It is
cut into 4x3 tiles on the floor palette: the outline goes to the darkest
shade, the petals to the light one and the yellow to the palest, so the
dead crown reads as a dry, faded husk. A tile with no art is left out
(0xFF in the map) and the floor shows through.

usage: python3 scripts/gen_briar_tiles.py [--check]  (needs Pillow: uv run --with pillow)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src/game/briar_tiles_gen.h"
OUT_FX = ROOT / "src/game/briar_fx_gen.h"
WRECK = ROOT / "assets/briar/wreck.png"
# Crown colours -> floor palette index (0 darkest, 1 floor, 2 light, 3 pale).
WRECK_MAP = {(16, 40, 32): 0, (40, 184, 88): 2, (255, 208, 64): 3}

# Bud on a plate: a swelling green knot, then the ripe bud, all gold. A ripe
# bud pulses: briar_fx.c uploads its two frames in turn over one tile id.
BUD_SWELL = """
01111110
11222211
12211221
12122121
12122121
12211221
11222211
01111110
"""
BUD_RIPE = """
03333330
33333333
33311333
33122133
33122133
33311333
33333333
03333330
"""
BUD_RIPE_B = """
00333300
03222230
32333323
32333323
32333323
32333323
03222230
00333300
"""
# Hits 1 and 2 of three crack it open, wider each time.
CRACK1 = """
03330330
33300333
33303333
33003333
33330033
33330333
33300333
03303330
"""
CRACK2 = """
03300330
33000033
30030033
33003003
30030033
33003003
33000033
03300330
"""
# The hedge's own cues (#1726), on BG tile ids no other Briar art uses.
LIT = """
03033030
33333323
03322330
33233233
33233233
03322330
32333333
03033030
"""
LIT_HEAD = """
33333333
33333333
33300333
33000033
33000033
33300333
33333333
33333333
"""
KNOT = """
30000003
33000033
03311330
00133100
00133100
03311330
33000033
30000003
"""
GULP = """
01222210
12233221
22333322
23333332
23333332
22333322
12233221
01222210
"""
VINE = """
00000000
00000000
00011000
00122100
00122100
00011000
00000000
00000000
"""
# Act III (§6): the hedge in flower: gold blooms with an emerald heart.
ROSE = [
    """
    01111110
    13333331
    33133133
    31322313
    31322313
    33133133
    13333331
    01111110
    """,
    """
    11011011
    13313331
    33322331
    13222231
    13222231
    33322331
    13313331
    11011011
    """,
]
# OBJ palette 6 (0 is clear): what the crown eats, two beats, and its young.
FOOD = ["""
00012000
00122100
01133110
13333331
13333331
13333331
01333310
00111100
""", """
00120000
00012100
00133100
01333310
01333310
00133100
00011000
00000000
"""]
SNAKELET = ["""
00111100
01222310
01221310
00122221
11012210
12112210
12222100
01111000
""", """
00011110
00122231
00122131
01222221
01221100
01222100
12222210
11111121
"""]
# Pollen Storm's column mark on the floor (floor palette): pale dots on the
# floor shade, three per tile, offset so a column reads as falling grains.
POLLEN = """
11111111
11131111
11333111
11131111
11111131
11111333
11111131
11111111
"""
# Dry twigs on the floor (background index 1, the floor shade): three
# variants so a dead hedge breaks up instead of tiling.
DEAD = [
    """
    11111111
    10011111
    11001101
    11100011
    11110011
    11101001
    11011110
    11111111
    """,
    """
    11111111
    11111001
    11110011
    10100111
    11000111
    11101101
    11110011
    11111111
    """,
    """
    11111111
    11101111
    11100111
    10010011
    11001001
    11110111
    11111011
    11111111
    """,
]


def tile_bytes(art):
    rows = [r.strip() for r in art.strip().splitlines()]
    assert len(rows) == 8 and all(len(r) == 8 for r in rows), rows
    out = []
    for r in rows:
        lo = hi = 0
        for c, ch in enumerate(r):
            v = int(ch)
            lo |= (v & 1) << (7 - c)
            hi |= ((v >> 1) & 1) << (7 - c)
        out += [lo, hi]
    return out


def wreck_tiles():
    from PIL import Image
    im = Image.open(WRECK).convert("RGBA")
    assert im.size == (32, 24), im.size
    tiles, tmap = [], []
    for ty in range(3):
        for tx in range(4):
            rows, used = [], False
            for y in range(8):
                row = ""
                for x in range(8):
                    p = im.getpixel((tx * 8 + x, ty * 8 + y))
                    if p[3] < 128:
                        row += "1"
                        continue
                    if p[:3] not in WRECK_MAP:
                        raise SystemExit(f"wreck.png: colour {p[:3]} at {tx*8+x},{ty*8+y} is off-palette")
                    row += str(WRECK_MAP[p[:3]])
                    used = True
                rows.append(row)
            if used:
                tmap.append(len(tiles))
                tiles.append("\n".join(rows))
            else:
                tmap.append(0xFF)
    return tiles, tmap


def emit_fx():
    """Animated tiles, for briar_fx.c: a ripe bud's two beats at 0, 1 and 2
    hits (a crack's second beat swaps emerald and gold), the food and the
    snakelets."""
    def flip(art):
        return art.replace("2", "x").replace("3", "2").replace("x", "3")

    def arr(name, tiles):
        data = [b for t in tiles for b in tile_bytes(t)]
        body = ",\n".join("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16])
                          for i in range(0, len(data), 16))
        return f"static const u8 {name}[{len(data)}] = {{\n{body}\n}};\n"
    return ("// Generated by scripts/gen_briar_tiles.py (#1726). Do not edit.\n"
            "// Included only by briar_fx.c.\n"
            + arr("fx_ripe_tiles", [BUD_RIPE, BUD_RIPE_B, CRACK1, flip(CRACK1),
                                    CRACK2, flip(CRACK2)])
            + arr("fx_food_tiles", FOOD)
            + arr("fx_snakelet_tiles", SNAKELET))


def emit():
    def arr(name, tiles):
        data = [b for t in tiles for b in tile_bytes(t)]
        body = ",\n".join("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16])
                          for i in range(0, len(data), 16))
        return f"static const u8 {name}[{len(data)}] = {{\n{body}\n}};\n"
    return ("// Generated by scripts/gen_briar_tiles.py (#1467). Do not edit.\n"
            "// Included only by briar_crown.c (bank 51).\n"
            + arr("br_bud_tiles", [BUD_SWELL, BUD_RIPE])
            + arr("br_cue_tiles", [CRACK1, CRACK2, LIT, LIT_HEAD, KNOT, GULP])
            + arr("br_vine_tile", [VINE])
            + arr("br_dead_tiles", DEAD)
            + arr("br_rose_tiles", ROSE)
            + arr("br_pollen_tiles", [POLLEN])
            + wreck_block())


def wreck_block():
    tiles, tmap = wreck_tiles()
    data = [b for t in tiles for b in tile_bytes(t)]
    body = ",\n".join("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16])
                      for i in range(0, len(data), 16))
    cells = ", ".join(f"0x{v:02X}" for v in tmap)
    return (f"#define BR_WRECK_TILES {len(tiles)}\n"
            f"static const u8 br_wreck_tiles[{len(data)}] = {{\n{body}\n}};\n"
            "// The 4x3 block, row by row: a tile index, or 0xFF for bare floor.\n"
            f"static const u8 br_wreck_map[12] = {{ {cells} }};\n")


def main():
    for out, text in ((OUT, emit()), (OUT_FX, emit_fx())):
        if "--check" in sys.argv:
            if out.read_text() != text:
                print(f"{out} is stale: run scripts/gen_briar_tiles.py")
                return 1
            continue
        out.write_text(text)
        print(f"wrote {out}")
    if "--check" in sys.argv:
        print("briar tiles up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
