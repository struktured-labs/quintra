#!/usr/bin/env python3
"""Reference PNGs for the 16x16 specialist sprite-eval run (#502).

  python3 scripts/export_specialist_refs.py OUT_DIR

For each specialist (Veil Magus, Hex Walker, Zag Dart, Fuse Hurler) writes
OUT_DIR/<name>_anchor.png: the shipped 16x16 Bane Brute (a GPT Image 2 body
already on cart) in that specialist's OBJ palette. It anchors size and style
only; the prompt asks for a NEW monster. Also writes <name>_old8.png (the
current 8x8 art at 1x, for the before/after sheet) and floor.png, a dark
dungeon floor swatch for the judges' preview.
"""
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GRIDS = (ROOT / "tools/crates/quintra-assets/src/grids.rs").read_text()

# OBJ palettes as loaded in dungeon rooms (src/game/room.c, stages.c):
# index 1 body, 2 outline/dark, 3 accent, as BGR555 (r, g, b) 5-bit.
PALETTES = {
    "veil_magus": [(13, 11, 20), (9, 4, 15), (28, 22, 31)],    # OBJ 6, Shadow Keep stage pal
    "hex_walker": [(8, 12, 28), (4, 6, 20), (20, 24, 31)],    # OBJ 3 crawler
    "zag_dart": [(31, 24, 4), (18, 12, 0), (31, 31, 14)],     # OBJ 5 coin
    "fuse_hurler": [(31, 12, 12), (16, 4, 4), (31, 26, 6)],   # OBJ 4 heart
}


def rgb8(c):
    return tuple((v << 3) | (v >> 2) for v in c)


def hexes(name):
    return ["#%02x%02x%02x" % rgb8(c) for c in PALETTES[name]]


def grid(const):
    m = re.search(rf"pub const {const}: \[&str; (\d+)\] = \[(.*?)\];", GRIDS, re.S)
    if not m:
        sys.exit(f"missing grid {const}")
    return re.findall(r'"([^"]*)"', m.group(2))


def png(rows, name, path):
    pal = [rgb8(c) for c in PALETTES[name]]
    h, w = len(rows), len(rows[0])
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in "123":
                im.putpixel((x, y), pal[int(ch) - 1] + (255,))
    im.save(path)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    bane = grid("BANE_BRUTE")
    for name in PALETTES:
        png(bane, name, out / f"{name}_anchor.png")
        png(grid(name.upper()), name, out / f"{name}_old8.png")
        print(f"  {name}: palette {hexes(name)}")
    Image.new("RGBA", (16, 16), (0x28, 0x24, 0x4A, 255)).save(out / "floor.png")


if __name__ == "__main__":
    main()
