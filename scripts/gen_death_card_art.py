#!/usr/bin/env python3
"""Generate the death card's hand-authored tiles (lore/death-screen plan §4).

Emits src/game/death_card_art.inc: CGB 2bpp tiles for the gold/teal frame
rails, 2-tile-tall score digits, the night panel (star, stone), a two-frame
campfire and the spark/tear OBJ tiles. Deterministic; run by hand after an
art change (the .inc is checked in so a plain `make` needs no Python).

usage: python3 scripts/gen_death_card_art.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src/game/death_card_art.inc"


def tile(rows):
    """rows: 8 strings of 8 chars '0'-'3' -> 16 bytes of CGB 2bpp."""
    assert len(rows) == 8, rows
    out = []
    for r in rows:
        assert len(r) == 8, r
        lo = hi = 0
        for x, ch in enumerate(r):
            v = int(ch)
            if v & 1:
                lo |= 0x80 >> x
            if v & 2:
                hi |= 0x80 >> x
        out += [lo, hi]
    return out


def blank():
    return ["0" * 8] * 8


def union(*tiles):
    out = []
    for y in range(8):
        row = ""
        for x in range(8):
            row += str(max(int(t[y][x]) for t in tiles))
        out.append(row)
    return out


# Frame rails: a bright gold line (3), a dark gold line (1) and a teal
# inner line (2). Horizontal rail runs across rows 2,3,5.
H = ["00000000", "00000000", "33333333", "11111111",
     "00000000", "22222222", "00000000", "00000000"]
V = ["00310200"] * 8
# Half rails used to build corners and tees.
H_RIGHT = ["00000000", "00000000", "00333333", "00111111",
           "00000000", "00000222", "00000000", "00000000"]
V_DOWN = ["00000000", "00000000", "00310200", "00310200",
          "00310200", "00310200", "00310200", "00310200"]
V_DOWN_INNER = ["00000000", "00000000", "00000000", "00000000",
                "00000000", "00000200", "00000200", "00000200"]
CORNER = ["00000000", "00333300", "03311330", "03133130",
          "03133130", "03311330", "00333300", "00000000"]  # gem
GEM_CORNER = union(CORNER)
# Tee with a branch downward (top rail meets a vertical divider).
TEE_DOWN = union(H, ["00000000", "00000000", "00000000", "00000000",
                     "00000000", "00000000", "00310200", "00310200"])
# Left rail with a branch to the right (row divider meets the outer rail).
TEE_RIGHT = union(V, ["00000000", "00000000", "00003333", "00001111",
                      "00000000", "00000222", "00000000", "00000000"])
TEE_UP = union(H, ["00310200", "00310200", "00000000", "00000000",
                   "00000000", "00000000", "00000000", "00000000"])
TEE_LEFT = [r[::-1] for r in TEE_RIGHT]

# 5x7 digit glyphs, drawn 2x tall and boldened to 6x14 inside 8x16.
DIGITS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
}


def big_digit(d):
    g = DIGITS[d]
    grid = [[0] * 8 for _ in range(16)]
    for y, row in enumerate(g):
        for x, ch in enumerate(row):
            if ch == "1":
                for yy in (1 + 2 * y, 2 + 2 * y):
                    for xx in (1 + x, 2 + x):     # bold: 2 px wide strokes
                        grid[yy][xx] = 3
    # Drop shadow (colour 1) one pixel right and down.
    shadow = [[0] * 8 for _ in range(16)]
    for y in range(16):
        for x in range(8):
            if grid[y][x] == 3:
                if y + 1 < 16 and x + 1 < 8 and grid[y + 1][x + 1] == 0:
                    shadow[y + 1][x + 1] = 1
    rows = ["".join(str(grid[y][x] or shadow[y][x]) for x in range(8))
            for y in range(16)]
    return tile(rows[:8]), tile(rows[8:])


STAR = ["00000000", "00000000", "00010000", "00131000",
        "00010000", "00000000", "00000010", "00000000"]
STONE = ["00122100", "01222210", "12222221", "12222221",
         "22222222", "22222222", "11111111", "00000000"]
FIRE_A_TOP = ["00000000", "00010000", "00110000", "00121000",
              "01121100", "01222100", "12232210", "12333210"]
FIRE_A_BOT = ["12333221", "12232221", "01222210", "00122100",
              "22000022", "22222222", "02222220", "00000000"]
FIRE_B_TOP = ["00000000", "00000100", "00001100", "00012100",
              "00112110", "01122210", "01223221", "12233321"]
FIRE_B_BOT = ["12333321", "12223221", "01222210", "00122100",
              "22000022", "22222222", "02222220", "00000000"]
# OBJ: spark (colour 3 core, 2 ring) and a teardrop (2 body, 3 glint).
SPARK = ["00000000", "00000000", "00020000", "00232000",
         "00020000", "00000000", "00000000", "00000000"]
TEAR = ["00000000", "00020000", "00020000", "00222000",
        "00232000", "00222000", "00000000", "00000000"]

BG = [
    ("DS_T_H", H), ("DS_T_V", V), ("DS_T_GEM", GEM_CORNER),
    ("DS_T_TEE_DOWN", TEE_DOWN), ("DS_T_TEE_UP", TEE_UP),
    ("DS_T_TEE_RIGHT", TEE_RIGHT), ("DS_T_TEE_LEFT", TEE_LEFT),
    ("DS_T_STAR", STAR), ("DS_T_STONE", STONE),
    ("DS_T_FIRE_A_TOP", FIRE_A_TOP), ("DS_T_FIRE_A_BOT", FIRE_A_BOT),
    ("DS_T_FIRE_B_TOP", FIRE_B_TOP), ("DS_T_FIRE_B_BOT", FIRE_B_BOT),
    ("DS_T_BLANK", blank()),
]


def main():
    lines = ["// AUTO-GENERATED by scripts/gen_death_card_art.py: DO NOT EDIT.",
             "// Included by src/game/death_screen.c (same bank as its reader).",
             "// BG tiles go to VRAM bank 1 from DS_BG_BASE; digits follow them.",
             ""]
    data = []
    for i, (name, rows) in enumerate(BG):
        lines.append(f"#define {name} (DS_BG_BASE + {i})")
        data += tile(rows)
    lines.append(f"#define DS_BG_COUNT {len(BG)}")
    lines.append(f"#define DS_T_DIGIT_TOP(d) (DS_BG_BASE + {len(BG)} + (d))")
    lines.append(f"#define DS_T_DIGIT_BOT(d) (DS_BG_BASE + {len(BG) + 10} + (d))")
    lines.append(f"#define DS_BG_TOTAL {len(BG) + 20}")
    tops, bots = [], []
    for d in "0123456789":
        t, b = big_digit(d)
        tops += t
        bots += b
    data += tops + bots
    lines.append("")
    lines.append(f"static const u8 ds_bg_tiles[{len(data)}] = {{")
    for i in range(0, len(data), 16):
        lines.append("    " + ", ".join(f"0x{v:02X}" for v in data[i:i + 16]) + ",")
    lines.append("};")
    obj = tile(SPARK) + tile(TEAR)
    lines.append("")
    lines.append("// OBJ (VRAM bank 1): spark, tear.")
    lines.append(f"static const u8 ds_obj_tiles[{len(obj)}] = {{")
    for i in range(0, len(obj), 16):
        lines.append("    " + ", ".join(f"0x{v:02X}" for v in obj[i:i + 16]) + ",")
    lines.append("};")
    OUT.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT} ({len(data) // 16} BG tiles, {len(obj) // 16} OBJ tiles)")


if __name__ == "__main__":
    main()
