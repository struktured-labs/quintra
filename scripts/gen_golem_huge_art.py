#!/usr/bin/env python3
"""Huge Golem art (#1306): torso BG tiles + fist OBJ tiles -> C.

Spec: docs/superpowers/specs/2026-12-15-huge-golem.md

Input art lives in assets/golem_huge/ as 4-colour indexed PNGs (index 0 =
background, 1..3 = the ramp):
  torso_left.png  the LEFT half of the statue, W/2 x H px (W, H multiples
                  of 8 and 16). The right half is its mirror (BG X-flip).
  glow.png        optional, same size: any non-zero pixel marks its 8x8
                  cell as a glow cell (BG palette 6, pulsed by the game).
  fist.png        32x16: two 16x16 poses side by side (open, clenched),
                  the LEFT fist; the right fist is the X-flipped OBJ.
  giant_fist.png  32x32: the four fists fused (#1742), 16 OBJ tiles in
                  reading order -> src/render/golem_giant_gen.c.

  --placeholder  writes those PNGs from the current 32x32 Golem
                 (src/render/sprites_gen.c, sprite_boss_stages, stage 6):
                 its left half upscaled 2x, and a 2x hand tile for each fist.
  --check        regenerate in memory and fail if src/render/golem_huge_gen.c
                 differs (CI drift gate).

Torso tiles land at bank-1 BG ids 40..54, 9..20, then 55..63 (36 at most; see the
spec for why those ids). Cells of all-zero pixels stay floor.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets" / "golem_huge"
OUT_C = ROOT / "src" / "render" / "golem_huge_gen.c"
OUT_H = ROOT / "src" / "render" / "golem_huge_gen.h"
# 40..54 first: 55..63 are the Colossus projection ids the colossal tests
# count, so they are used only when the art needs more than 27 tiles.
TILE_IDS = list(range(40, 55)) + list(range(9, 21)) + list(range(55, 64))
ATTR_BANK1 = 0x08
ATTR_XFLIP = 0x20
ATTR_YFLIP = 0x40
PAL_BODY, PAL_GLOW = 5, 6
GOLEM_STAGE = 6


# ------------------------------------------------------------ tile codec

def decode_tile(b: bytes) -> list[list[int]]:
    rows = []
    for r in range(8):
        lo, hi = b[2 * r], b[2 * r + 1]
        rows.append([((lo >> (7 - c)) & 1) | (((hi >> (7 - c)) & 1) << 1) for c in range(8)])
    return rows


def encode_tile(px: list[list[int]]) -> bytes:
    out = bytearray()
    for r in range(8):
        lo = hi = 0
        for c in range(8):
            v = px[r][c]
            lo |= (v & 1) << (7 - c)
            hi |= ((v >> 1) & 1) << (7 - c)
        out += bytes((lo, hi))
    return bytes(out)


def flip_x(t):
    return [list(reversed(r)) for r in t]


def flip_y(t):
    return list(reversed([list(r) for r in t]))


def cells(img: Image.Image, x0: int, y0: int) -> list[list[int]]:
    return [[img.getpixel((x0 + c, y0 + r)) & 3 for c in range(8)] for r in range(8)]


# ------------------------------------------------------------ placeholder

def golem_sprite() -> Image.Image:
    src = (ROOT / "src/render/sprites_gen.c").read_text()
    m = re.search(r"sprite_boss_stages\[\d+\]\s*=\s*\{([^}]*)\}", src)
    data = bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", m.group(1)))
    base = GOLEM_STAGE * 256
    img = Image.new("P", (32, 32), 0)
    for t in range(16):
        px = decode_tile(data[base + 16 * t: base + 16 * t + 16])
        tx, ty = (t % 4) * 8, (t // 4) * 8
        for r in range(8):
            for c in range(8):
                img.putpixel((tx + c, ty + r), px[r][c])
    return img


def write_placeholder() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    g = golem_sprite()
    left = g.crop((0, 0, 16, 32)).resize((32, 64), Image.NEAREST)
    left.putpalette([0, 0, 0, 120, 80, 30, 200, 150, 60, 255, 230, 140])
    left.save(ASSETS / "torso_left.png")
    glow = Image.new("P", (32, 64), 0)
    for y in range(24, 40):                 # the chest's inner 8 px column
        for x in range(24, 32):
            glow.putpixel((x, y), 1)
    glow.save(ASSETS / "glow.png")
    fist = Image.new("P", (32, 16), 0)
    hand = g.crop((0, 16, 8, 24)).resize((16, 16), Image.NEAREST)
    fist.paste(hand, (0, 0))
    fist.paste(hand.transpose(Image.FLIP_TOP_BOTTOM), (16, 0))
    fist.putpalette(left.getpalette())
    fist.save(ASSETS / "fist.png")


# ------------------------------------------------------------ build

def build() -> str:
    left = Image.open(ASSETS / "torso_left.png")
    hw, h = left.size
    assert hw % 8 == 0 and h % 8 == 0, "torso size must be a multiple of 8"
    gw, gh = 2 * hw // 8, h // 8
    glow_img = Image.open(ASSETS / "glow.png") if (ASSETS / "glow.png").exists() else None
    uniq: list[list[list[int]]] = []
    keys: dict[bytes, tuple[int, int]] = {}

    def lookup(px):
        for flips, f in ((0, lambda t: t), (ATTR_XFLIP, flip_x), (ATTR_YFLIP, flip_y),
                         (ATTR_XFLIP | ATTR_YFLIP, lambda t: flip_x(flip_y(t)))):
            k = encode_tile(f(px))
            if k in keys:
                return keys[k][0], flips
        keys[encode_tile(px)] = (len(uniq), 0)
        uniq.append(px)
        return len(uniq) - 1, 0

    tmap, attr = [0] * (gw * gh), [0] * (gw * gh)
    for cy in range(gh):
        for cx in range(gw // 2):
            px = cells(left, cx * 8, cy * 8)
            if not any(any(r) for r in px):
                continue
            glow = bool(glow_img) and any(
                glow_img.getpixel((cx * 8 + c, cy * 8 + r))
                for r in range(8) for c in range(8))
            idx, flips = lookup(px)
            pal = PAL_GLOW if glow else PAL_BODY
            li = cy * gw + cx
            ri = cy * gw + (gw - 1 - cx)
            tmap[li] = tmap[ri] = idx + 1
            attr[li] = ATTR_BANK1 | pal | flips
            attr[ri] = ATTR_BANK1 | pal | (flips ^ ATTR_XFLIP)
    if len(uniq) > len(TILE_IDS):
        sys.exit(f"torso needs {len(uniq)} unique tiles; {len(TILE_IDS)} fit (spec)")
    ids = [TILE_IDS[v - 1] if v else 0 for v in tmap]

    fist = Image.open(ASSETS / "fist.png")
    assert fist.size == (32, 16), "fist.png is two 16x16 poses side by side"
    fist_tiles = b""
    for pose in range(2):
        for ty in range(2):
            for tx in range(2):
                fist_tiles += encode_tile(cells(fist, pose * 16 + tx * 8, ty * 8))

    def arr(name, data, per=16):
        rows = [", ".join(f"0x{b:02X}" for b in data[i:i + per]) for i in range(0, len(data), per)]
        return f"const u8 {name}[{len(data)}] = {{\n    " + ",\n    ".join(rows) + "\n};\n"

    torso = b"".join(encode_tile(t) for t in uniq)
    return (
        "#pragma bank 42   /* pinned: banks 1-31 are full (CLAUDE.md) */\n"
        "// Generated by scripts/gen_golem_huge_art.py from assets/golem_huge/.\n"
        "// Do not edit: change the PNGs and regenerate (--check gates drift).\n"
        "#include \"core/types.h\"\n#include \"render/golem_huge_gen.h\"\n\n"
        f"const u8 gh_torso_count = {len(uniq)};\n"
        + arr("gh_torso_tiles", torso)
        + arr("gh_torso_map", bytes(ids), gw)
        + arr("gh_torso_attr", bytes(attr), gw)
        + arr("gh_fist_tiles", fist_tiles)
    ), gw, gh, len(uniq)


def header(gw: int, gh: int) -> str:
    return (
        "#ifndef QUINTRA_GOLEM_HUGE_GEN_H\n#define QUINTRA_GOLEM_HUGE_GEN_H\n"
        "// Generated by scripts/gen_golem_huge_art.py. Bank 42.\n"
        "#include \"core/types.h\"\n\n"
        f"#define GH_W {gw}            // torso width in tiles\n"
        f"#define GH_H {gh}            // torso height in tiles\n"
        "extern const u8 gh_torso_count;\n"
        "extern const u8 gh_torso_tiles[];   // gh_torso_count tiles, ids 40..54, 9..20, 55..63\n"
        "extern const u8 gh_torso_map[];     // GH_W*GH_H BG ids, 0 = floor\n"
        "extern const u8 gh_torso_attr[];    // bank-1 + palette + flips\n"
        "extern const u8 gh_fist_tiles[];    // 2 poses x 4 tiles (TL, TR, BL, BR)\n\n#endif\n"
    )


GIANT_C = ROOT / "src" / "render" / "golem_giant_gen.c"


def build_giant() -> str:
    img = Image.open(ASSETS / "giant_fist.png")
    assert img.size == (32, 32), "giant_fist.png is 32x32"
    data = b"".join(encode_tile(cells(img, x * 8, y * 8)) for y in range(4) for x in range(4))
    rows = [", ".join(f"0x{b:02X}" for b in data[i:i + 16]) for i in range(0, len(data), 16)]
    c = ("#pragma bank 62   /* pinned: game/golem_fuse.c's bank has no room */\n"
         "// Generated by scripts/gen_golem_huge_art.py from assets/golem_huge/giant_fist.png.\n"
         "// Do not edit: change the PNG and regenerate (--check gates drift).\n"
         "#include <gb/gb.h>\n#include \"core/types.h\"\n#include \"game/golem_fuse.h\"\n\n"
         f"static const u8 gh_giant_tiles[{len(data)}] = {{\n    " + ",\n    ".join(rows) + "\n};\n\n"
         "// The slots the fists (40..47) and the idols (48..55) use otherwise.\n"
         "void golem_fuse_tiles(void) BANKED {\n"
         "    set_sprite_data(40, 16, gh_giant_tiles);\n}\n")
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.placeholder:
        write_placeholder()
    c, gw, gh, n = build()
    h = header(gw, gh)
    gc = build_giant()
    if a.check:
        ok = OUT_C.read_text() == c and OUT_H.read_text() == h \
            and GIANT_C.read_text() == gc
        print(f"[golem-huge] {'PASS' if ok else 'FAIL'} generated C matches assets/golem_huge/")
        return 0 if ok else 1
    OUT_C.write_text(c)
    OUT_H.write_text(h)
    GIANT_C.write_text(gc)
    print(f"[golem-huge] torso {gw}x{gh} tiles, {n} unique (of {len(TILE_IDS)}), fists 8 tiles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
