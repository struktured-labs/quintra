#!/usr/bin/env python3
"""Harkstone art (#1445): the 48x48 BG-tile body and its wreck -> C.

Spec: docs/superpowers/specs/2026-12-16-harkstone-overhaul.md

Input art lives in assets/harkstone/ as 4-colour indexed PNGs (0 = open,
which shows BG colour 0 = the arena floor shade; 1 = the cyan body;
2 = the navy outline; 3 = the cream highlight). Both come from the
sprite-eval pipeline (gpt-image-2.6-sunburst, Claude judges); the configs
and the judged winners live in the boss lane's artifacts, not here.

  body.png   48x48, the living stone (left/right mirror is deduped by X-flip)
  wreck.png  48x48, the defeated stone (#1443): uploaded over the same tile
             ids when Harkstone falls

Glow cells (BG palette 6, pulsed by the game: the visor, the chest prism) and
ear cells (also palette 6; the ears' listening tilt is a 1 px shift of these
cells' own pixels toward the centre, computed here) are listed below by tile.

Tiles land at bank-1 BG ids 40..54, 9..20, then 55..63 (the huge Golem's and
Hydra's ids: the three never share an arena). Cells of all-zero pixels stay
the floor under the body.

  --check   regenerate in memory and fail if src/render/harkstone_gen.c
            differs (CI drift gate).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets" / "harkstone"
OUT_C = ROOT / "src" / "render" / "harkstone_gen.c"
OUT_H = ROOT / "src" / "render" / "harkstone_gen.h"
TILE_IDS = list(range(40, 55)) + list(range(9, 21)) + list(range(55, 64))
ATTR_BANK1 = 0x08
ATTR_XFLIP = 0x20
ATTR_YFLIP = 0x40
PAL_BODY, PAL_GLOW = 5, 6
# The wreck is drawn in the room's floor palette (slot 0), the one slot nothing
# borrows after the kill: slots 5/6 are the HUD's notice and MP palettes once
# the stone is gone, and slot 2 is the opened exit door's (room_doors.c).
# Floor colour 2 is the arena floor itself; the light has gone out of the
# stone, so the crystal shades become grey stone with dark edges.
PAL_WRECK = 0
WRECK_REMAP = (2, 3, 0, 3)    # wreck.png index -> boss_arena_floor_palette index
W = H = 6                     # tiles
BANK = 49

# (col, row) tiles on the glow palette: the visor and the chest prism.
GLOW = {(2, 2), (3, 2), (2, 3), (3, 3), (2, 4), (3, 4)}
# The listening ears: the two side crown spires (left cell; the right is its
# mirror). They also glow, and they tilt (EAR_TILT).
EARS = [(1, 1)]


def encode_tile(px):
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


def cell(img, cx, cy):
    return [[img.getpixel((cx * 8 + c, cy * 8 + r)) & 3 for c in range(8)] for r in range(8)]


def pack(img, mirrored, remap=None, pal_all=None):
    """Unique tiles (deduped with flips), the W*H id map (0 = open) and attrs.
    remap recolours pixel indices after the open-cell test; pal_all sets one
    palette for every cell."""
    uniq, keys = [], {}

    def lookup(px):
        for flips, f in ((0, lambda t: t), (ATTR_XFLIP, flip_x), (ATTR_YFLIP, flip_y),
                         (ATTR_XFLIP | ATTR_YFLIP, lambda t: flip_x(flip_y(t)))):
            k = encode_tile(f(px))
            if k in keys:
                return keys[k], flips
        keys[encode_tile(px)] = len(uniq)
        uniq.append(px)
        return len(uniq) - 1, 0

    tmap, attr, slot = [0] * (W * H), [0] * (W * H), {}
    for cy in range(H):
        for cx in range(W):
            if mirrored and cx >= W // 2:
                continue
            px = cell(img, cx, cy)
            if not any(any(r) for r in px):
                continue
            if remap:
                px = [[remap[v] for v in r] for r in px]
            idx, flips = lookup(px)
            slot[(cx, cy)] = idx
            pal = PAL_GLOW if ((cx, cy) in GLOW or (cx, cy) in EARS) and mirrored else PAL_BODY
            if pal_all is not None:
                pal = pal_all
            tmap[cy * W + cx] = idx + 1
            attr[cy * W + cx] = ATTR_BANK1 | pal | flips
            if mirrored:
                m = cy * W + (W - 1 - cx)
                tmap[m] = idx + 1
                attr[m] = ATTR_BANK1 | pal | (flips ^ ATTR_XFLIP)
    if len(uniq) > len(TILE_IDS):
        sys.exit(f"needs {len(uniq)} unique tiles; {len(TILE_IDS)} fit (spec)")
    ids = [TILE_IDS[v - 1] if v else 0 for v in tmap]
    return uniq, ids, attr, slot


def ear_tilt(img):
    """The ear cells with their pixels shifted 1 px toward the head (the
    listening lean), as (id index into the body set, tile bytes)."""
    out = []
    for cx, cy in EARS:
        px = cell(img, cx, cy)
        out.append([[px[r][c - 1] if c > 0 else 0 for c in range(8)] for r in range(8)])
    return out


def build():
    body = Image.open(ASSETS / "body.png")
    wreck = Image.open(ASSETS / "wreck.png")
    assert body.size == (W * 8, H * 8) and wreck.size == (W * 8, H * 8)
    mism = sum(1 for y in range(H * 8) for x in range(W * 4)
               if body.getpixel((x, y)) != body.getpixel((W * 8 - 1 - x, y)))
    if mism:
        sys.exit(f"body.png is not left/right symmetric ({mism} px)")
    b_uniq, b_ids, b_attr, b_slot = pack(body, True)
    w_uniq, w_ids, w_attr, _ = pack(wreck, False, WRECK_REMAP, PAL_WRECK)
    tilt = ear_tilt(body)
    ear_ids = [TILE_IDS[b_slot[e]] for e in EARS]

    def arr(name, data, per=16):
        rows = [", ".join(f"0x{b:02X}" for b in data[i:i + per]) for i in range(0, len(data), per)]
        return f"const u8 {name}[{len(data)}] = {{\n    " + ",\n    ".join(rows) + "\n};\n"

    c = (
        f"#pragma bank {BANK}   /* pinned: banks 1-31 are full (CLAUDE.md) */\n"
        "// Generated by scripts/gen_harkstone_art.py from assets/harkstone/.\n"
        "// Do not edit: change the PNGs and regenerate (--check gates drift).\n"
        "#include \"core/types.h\"\n#include \"render/harkstone_gen.h\"\n\n"
        f"const u8 hk_body_count = {len(b_uniq)};\n"
        + arr("hk_body_tiles", b"".join(encode_tile(t) for t in b_uniq))
        + arr("hk_body_map", bytes(b_ids), W)
        + arr("hk_body_attr", bytes(b_attr), W)
        + f"const u8 hk_wreck_count = {len(w_uniq)};\n"
        + arr("hk_wreck_tiles", b"".join(encode_tile(t) for t in w_uniq))
        + arr("hk_wreck_map", bytes(w_ids), W)
        + arr("hk_wreck_attr", bytes(w_attr), W)
        + arr("hk_ear_rest", b"".join(encode_tile(cell(body, cx, cy)) for cx, cy in EARS))
        + arr("hk_ear_tilt", b"".join(encode_tile(t) for t in tilt))
    )
    h = (
        "#ifndef QUINTRA_HARKSTONE_GEN_H\n#define QUINTRA_HARKSTONE_GEN_H\n"
        f"// Generated by scripts/gen_harkstone_art.py. Bank {BANK}.\n"
        "#include \"core/types.h\"\n\n"
        f"#define HK_W {W}             // body width in tiles\n"
        f"#define HK_H {H}             // body height in tiles\n"
        f"#define HK_EAR_ID {ear_ids[0]}       // BG id of the ear tile (both ears: the right is X-flipped)\n"
        "extern const u8 hk_body_count;\n"
        "extern const u8 hk_body_tiles[];   // hk_body_count tiles, ids 40..54, 9..20, 55..63\n"
        "extern const u8 hk_body_map[];     // HK_W*HK_H BG ids, 0 = open floor\n"
        "extern const u8 hk_body_attr[];    // bank-1 + palette + flips\n"
        "extern const u8 hk_wreck_count;\n"
        "extern const u8 hk_wreck_tiles[];  // uploaded over the same ids on the kill\n"
        "extern const u8 hk_wreck_map[];\n"
        "extern const u8 hk_wreck_attr[];\n"
        "extern const u8 hk_ear_rest[];     // the ear tile at rest\n"
        "extern const u8 hk_ear_tilt[];     // leaning 1 px toward the head (listening)\n\n#endif\n"
    )
    return c, h, len(b_uniq), len(w_uniq)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    c, h, nb, nw = build()
    if a.check:
        ok = OUT_C.read_text() == c and OUT_H.read_text() == h
        print(f"[harkstone] {'PASS' if ok else 'FAIL'} generated C matches assets/harkstone/")
        return 0 if ok else 1
    OUT_C.write_text(c)
    OUT_H.write_text(h)
    print(f"[harkstone] body {W}x{H} tiles: {nb} unique; wreck {nw} unique (of {len(TILE_IDS)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
