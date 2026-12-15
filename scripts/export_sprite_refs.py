#!/usr/bin/env python3
"""Export hero sprites as 1x RGBA PNGs for sprite-eval (tools/sprite_eval/quintra-hero.yaml).

Reads the on-cart grids (grids.rs, hero_dirs.rs) and the OBJ palettes and
writes, per hero <cls>:
  <cls>_native.png            the native idle (front for Wolfkin/Picsean/Vespine,
                              right profile for Sauran/Corvin)
  <cls>_native_walk_a/b.png   its walk beats
  <cls>_<view>.png            each hero_dirs view (side/down/up) and its _walk_a/_b
  <cls>_ascended.png          the Spirit Convergence native frame
  <cls>_asc_<view>.png        each powered-up hero_dirs view (#643)
plus floor.png, an 8x8 stage-1 dungeon floor tile.

  python3 scripts/export_sprite_refs.py [OUT_DIR]   (default tmp/sprite_refs)
"""
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GRIDS = (ROOT / "tools/crates/quintra-assets/src/grids.rs").read_text()
DIRS = (ROOT / "tools/crates/quintra-assets/src/hero_dirs.rs").read_text()
# class_obj_palettes (src/render/class_palettes.c): body, outline, highlight (RGB555)
PALETTES = {
    "wolfkin": ((28, 22, 14), (14, 8, 4), (30, 28, 20)),
    "sauran": ((10, 24, 8), (4, 12, 4), (24, 30, 12)),
    "corvin": ((14, 10, 22), (6, 4, 12), (26, 24, 30)),
    "picsean": ((10, 20, 28), (4, 8, 18), (20, 30, 30)),
    "vespine": ((30, 26, 6), (12, 10, 2), (30, 14, 4)),
}
FLOOR = (136, 128, 176)
FLOOR_DARK = (88, 80, 120)
FLOOR_LIGHT = (184, 176, 224)


def rgb8(c):
    return tuple(round(v * 255 / 31) for v in c)


def hexes(cls):
    return ["#%02x%02x%02x" % rgb8(c) for c in PALETTES[cls]]


def grid(src, name):
    m = re.search(rf"pub const {name}: \[&str; 16\] = \[(.*?)\];", src, re.S)
    if not m:
        return None
    return re.findall(r'"([^"]+)"', m.group(1))


def save(rows, cls, path):
    pal = [None] + [rgb8(c) + (255,) for c in PALETTES[cls]]
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch != ".":
                im.putpixel((x, y), pal[int(ch)])
    im.save(path)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "tmp/sprite_refs")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):      # never let a stale export stand in for a missing sprite
        old.unlink()
    n = 0
    for cls in PALETTES:
        C = cls.upper()
        for name, src, fn in ((C, GRIDS, "native"), (f"{C}_WALK_A", GRIDS, "native_walk_a"),
                              (f"{C}_WALK_B", GRIDS, "native_walk_b"), (f"{C}_ASCENDED", GRIDS, "ascended")):
            rows = grid(src, name)
            if rows:
                save(rows, cls, out / f"{cls}_{fn}.png")
                n += 1
        for view in ("SIDE", "DOWN", "UP"):
            for suf in ("", "_WALK_A", "_WALK_B"):
                rows = grid(DIRS, f"{C}_{view}{suf}")
                if rows:
                    save(rows, cls, out / f"{cls}_{view.lower()}{suf.lower()}.png")
                    n += 1
            rows = grid(DIRS, f"{C}_ASC_{view}")   # powered-up views (#567): <cls>_asc_<view>.png
            if rows:
                save(rows, cls, out / f"{cls}_asc_{view.lower()}.png")
                n += 1
    tile = Image.new("RGB", (8, 8), FLOOR)
    tile.putpixel((2, 3), FLOOR_DARK)
    tile.putpixel((6, 6), FLOOR_DARK)
    tile.putpixel((5, 1), FLOOR_LIGHT)
    tile.save(out / "floor.png")
    print(f"wrote {n} sprites + floor.png to {out}")
    for cls in PALETTES:
        print(f"  {cls}: palette {hexes(cls)}")


if __name__ == "__main__":
    main()
