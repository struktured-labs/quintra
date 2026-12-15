"""Decode the five shipped heroes' frames from the ROM C tables -> 1x RGBA PNGs."""
import re, sys
from pathlib import Path
from PIL import Image
REPO = Path(sys.argv[1]); OUT = Path(sys.argv[2])
HEROES = ["wolfkin", "sauran", "corvin", "picsean", "vespine"]
FRAMES = ["", "_walk_a", "_walk_b", "_hurt", "_claim", "_ascended", "_ascended_step"]
src = "".join((REPO / "src/render" / f).read_text() for f in
              ["sprites_gen.c", "sprites_motion_gen.c", "sprites_ascended_gen.c", "sprites_ascended_motion_gen.c", "class_palettes.c"])
def arr(name):
    m = re.search(r"const u8 " + re.escape(name) + r"\[(\d+)\] = \{([^}]*)\}", src)
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", m.group(2))) if m else None
pm = re.search(r"class_obj_palettes\[5\]\[4\] = \{(.*?)\};", src, re.S).group(1)
pals = [[tuple(int(c) for c in t) for t in re.findall(r"BGR555\(\s*(\d+),\s*(\d+),\s*(\d+)\)", r)] for r in re.findall(r"\{([^}]*)\}", pm)]
def c15(v): return tuple(c * 255 // 31 for c in v)
def tile(b, img, ox, oy, pal):
    for y in range(8):
        lo, hi = b[y * 2], b[y * 2 + 1]
        for x in range(8):
            v = ((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
            if v: img.putpixel((ox + x, oy + y), c15(pal[v]) + (255,))
for i, h in enumerate(HEROES):
    for f in FRAMES:
        b = arr(f"sprite_class_{h}{f}")
        if b is None: print("missing", h, f); continue
        n = len(b) // 16
        rows = 2 if n == 4 else 1
        img = Image.new("RGBA", (16, 8 * rows), (0, 0, 0, 0))
        # 8x8 OBJ tiles, row-major (TL, TR, BL, BR); a 2-tile strip is L, R
        order = [(0, 0), (8, 0), (0, 8), (8, 8)] if n == 4 else [(0, 0), (8, 0)]
        for t, (ox, oy) in enumerate(order): tile(b[t * 16:(t + 1) * 16], img, ox, oy, pals[i])
        img.save(OUT / f"{h}{f or '_idle'}.png")
print("palettes", [[("#%02x%02x%02x" % c15(v)) for v in p] for p in pals])
