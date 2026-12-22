#!/usr/bin/env python3
"""Huge boss wrecks (#1443): the ruined BG body a huge Golem or Hydra leaves.

After the kill a huge boss's BG body stays in its arena as a wreck: the same
footprint, redrawn broken (cracked, slumped, X-eyed), so it reads as
destroyed by its shape and not only its colour (Carmelo, #1443).

Input: assets/boss_wrecks/<boss>_wreck_left.png, the LEFT half of the wreck
as a 4-colour indexed PNG (index 0 = floor, 1..3 = the boss's ramp), the
same size as the live body's left half. The right half is its mirror (BG
X-flip), as for the live art.

The wreck reuses the live body's bank-1 tile ids (40..54, 9..20, 55..63):
after the kill the live tiles are no longer drawn, so the wreck costs no
VRAM. The collapse (src/game/boss_wreck.c) slumps the live body first, so
it also needs the live map; that is copied here from the live generators'
output (src/render/golem_huge_gen.c, hydra_huge_gen.c), so the wreck bank
holds everything it draws.

  --import BOSS:RUN:ID  write assets/boss_wrecks/BOSS_wreck_left.png from a
                        sprite-eval candidate (RUN = its --out dir, ID = the
                        candidate letter): the left half of its first frame.
  --check               regenerate in memory and fail if the C differs.
  --sheet PNG           write a contact sheet: live, wreck (4x, in-game
                        palette) for each boss.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets" / "boss_wrecks"
OUT_C = ROOT / "src" / "render" / "boss_wreck_gen.c"
OUT_H = ROOT / "src" / "render" / "boss_wreck_gen.h"
TILE_IDS = list(range(40, 55)) + list(range(9, 21)) + list(range(55, 64))
ATTR_BANK1, ATTR_XFLIP, ATTR_YFLIP = 0x08, 0x20, 0x40
# BG palette 2 (BGPAL_CRYSTAL). The live body's 5 and 6 are the HUD's (the
# Will meter and notices reload 5 after the kill, which turned the dead body
# purple on black); a huge boss's arena draws no crystal tiles once the
# Colossus projection is floored at the kill, so the wreck owns slot 2.
PAL_WRECK = 2
FLOOR_RGB = (24, 24, 40)

# boss: (live generated C, array prefix, width define, height define, live left PNG)
BOSSES = {
    "golem": ("golem_huge_gen", "gh_torso", "GH_W", "GH_H", "golem_huge/torso_left.png"),
    "hydra": ("hydra_huge_gen", "hh_body", "HH_W", "HH_H", "hydra_huge/body_left.png"),
}


def decode_tile(b: bytes) -> list[list[int]]:
    return [[((b[2 * r] >> (7 - c)) & 1) | (((b[2 * r + 1] >> (7 - c)) & 1) << 1)
             for c in range(8)] for r in range(8)]


def encode_tile(px) -> bytes:
    out = bytearray()
    for r in range(8):
        lo = hi = 0
        for c in range(8):
            lo |= (px[r][c] & 1) << (7 - c)
            hi |= ((px[r][c] >> 1) & 1) << (7 - c)
        out += bytes((lo, hi))
    return bytes(out)


def flip_x(t):
    return [list(reversed(r)) for r in t]


def flip_y(t):
    return [list(r) for r in reversed(t)]


def live(boss: str) -> tuple[int, int, bytes, bytes]:
    """The live body's width, height (tiles), map and attrs, from its generated C."""
    stem, prefix, wdef, hdef, _ = BOSSES[boss]
    h = (ROOT / "src" / "render" / f"{stem}.h").read_text()
    c = (ROOT / "src" / "render" / f"{stem}.c").read_text()
    w = int(re.search(rf"#define {wdef} (\d+)", h).group(1))
    hh = int(re.search(rf"#define {hdef} (\d+)", h).group(1))

    def arr(name):
        body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", c, re.S).group(1)
        return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", body))
    return w, hh, arr(f"{prefix}_map"), arr(f"{prefix}_attr")


def build_boss(boss: str):
    gw, gh, live_map, live_attr = live(boss)
    left = Image.open(ASSETS / f"{boss}_wreck_left.png")
    if left.mode != "P":
        sys.exit(f"{boss}_wreck_left.png must be indexed (P mode)")
    if left.size != (gw * 4, gh * 8):
        sys.exit(f"{boss}_wreck_left.png is {left.size}; the live body's left half is {(gw * 4, gh * 8)}")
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

    tmap, attr = [0] * (gw * gh), [0] * (gw * gh)
    for cy in range(gh):
        for cx in range(gw // 2):
            px = [[left.getpixel((cx * 8 + c, cy * 8 + r)) & 3 for c in range(8)] for r in range(8)]
            if not any(any(r) for r in px):
                continue
            idx, flips = lookup(px)
            li, ri = cy * gw + cx, cy * gw + (gw - 1 - cx)
            tmap[li] = tmap[ri] = TILE_IDS[idx] if idx < len(TILE_IDS) else 0
            attr[li] = ATTR_BANK1 | PAL_WRECK | flips
            attr[ri] = ATTR_BANK1 | PAL_WRECK | (flips ^ ATTR_XFLIP)
    if len(uniq) > len(TILE_IDS):
        sys.exit(f"{boss} wreck needs {len(uniq)} unique tiles; the live body's {len(TILE_IDS)} ids fit")
    return gw, gh, b"".join(encode_tile(t) for t in uniq), len(uniq), bytes(tmap), bytes(attr), live_map, live_attr


def arr(name, data, per=16):
    rows = [", ".join(f"0x{b:02X}" for b in data[i:i + per]) for i in range(0, len(data), per)]
    return f"const u8 {name}[{len(data)}] = {{\n    " + ",\n    ".join(rows) + "\n};\n"


def build() -> tuple[str, str, dict]:
    c = ("#pragma bank 48   /* pinned with src/game/boss_wreck.c (banks 1-31 are full) */\n"
         "// Generated by scripts/gen_boss_wreck_art.py from assets/boss_wrecks/.\n"
         "// Do not edit: change the PNGs and regenerate (--check gates drift).\n"
         "#include \"core/types.h\"\n#include \"render/boss_wreck_gen.h\"\n\n")
    h = ("#ifndef QUINTRA_BOSS_WRECK_GEN_H\n#define QUINTRA_BOSS_WRECK_GEN_H\n"
         "// Generated by scripts/gen_boss_wreck_art.py. Bank 48.\n"
         "#include \"core/types.h\"\n\n")
    info = {}
    for boss in BOSSES:
        gw, gh, tiles, n, tmap, attr, lmap, lattr = build_boss(boss)
        info[boss] = (gw, gh, n)
        p = f"bw_{boss}"
        c += (f"const u8 {p}_count = {n};\n" + arr(f"{p}_tiles", tiles)
              + arr(f"{p}_map", tmap, gw) + arr(f"{p}_attr", attr, gw)
              + arr(f"{p}_live_map", lmap, gw) + arr(f"{p}_live_attr", lattr, gw))
        h += (f"#define BW_{boss.upper()}_W {gw}\n#define BW_{boss.upper()}_H {gh}\n"
              f"extern const u8 {p}_count;\n"
              f"extern const u8 {p}_tiles[];      // {p}_count tiles, ids 40..54, 9..20, 55..63\n"
              f"extern const u8 {p}_map[];        // W*H BG ids, 0 = floor\n"
              f"extern const u8 {p}_attr[];       // bank-1 + palette 2 + flips\n"
              f"extern const u8 {p}_live_map[];   // the live body (for the slump)\n"
              f"extern const u8 {p}_live_attr[];\n\n")
    h += "#endif\n"
    return c, h, info


def import_candidate(spec: str) -> None:
    boss, run, cid = spec.split(":")
    d = json.loads((Path(run) / "candidates" / f"{cid}.json").read_text())
    rows = d["frames"][0]
    gw, gh, *_ = live(boss)
    if (len(rows[0]), len(rows)) != (gw * 8, gh * 8):
        sys.exit(f"candidate is {len(rows[0])}x{len(rows)}; {boss}'s body is {gw * 8}x{gh * 8}")
    src = Image.open(ROOT / "assets" / BOSSES[boss][4])
    img = Image.new("P", (gw * 4, gh * 8), 0)
    img.putpalette(src.getpalette()[:12] + [0] * (768 - 12))
    for y, r in enumerate(rows):
        for x, ch in enumerate(r[:gw * 4]):
            img.putpixel((x, y), 0 if ch == "." else int(ch))
    ASSETS.mkdir(parents=True, exist_ok=True)
    img.save(ASSETS / f"{boss}_wreck_left.png")
    print(f"[boss-wreck] {boss} <- {run} {cid}")


def sheet(path: Path) -> None:
    panels = []
    for boss, (_, _, _, _, live_png) in BOSSES.items():
        for src in (ROOT / "assets" / live_png, ASSETS / f"{boss}_wreck_left.png"):
            left = Image.open(src)
            pal = left.getpalette()[:12]
            cols = [FLOOR_RGB] + [tuple(pal[i * 3:i * 3 + 3]) for i in (1, 2, 3)]
            w, h = left.size
            im = Image.new("RGB", (w * 2, h))
            for y in range(h):
                for x in range(w):
                    c = cols[left.getpixel((x, y)) & 3]
                    im.putpixel((x, y), c)
                    im.putpixel((2 * w - 1 - x, y), c)
            panels.append((f"{boss} {'live' if 'wreck' not in src.name else 'wreck'}", im.resize((w * 8, h * 4), Image.NEAREST)))
    W = sum(p.width for _, p in panels) + 12 * len(panels)
    H = max(p.height for _, p in panels) + 24
    out = Image.new("RGB", (W, H), (40, 40, 48))
    d = ImageDraw.Draw(out)
    x = 6
    for label, p in panels:
        out.paste(p, (x, 22))
        d.text((x, 5), label, fill=(240, 240, 240))
        x += p.width + 12
    out.save(path)
    print(f"[boss-wreck] sheet -> {path}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--import", dest="imports", action="append", default=[])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--sheet", type=Path)
    a = ap.parse_args()
    for spec in a.imports:
        import_candidate(spec)
    c, h, info = build()
    if a.sheet:
        sheet(a.sheet)
    if a.check:
        ok = (OUT_C.exists() and OUT_H.exists()
              and OUT_C.read_text() == c and OUT_H.read_text() == h)
        print(f"[boss-wreck] {'PASS' if ok else 'FAIL'} generated C matches assets/boss_wrecks/")
        return 0 if ok else 1
    OUT_C.write_text(c)
    OUT_H.write_text(h)
    for boss, (gw, gh, n) in info.items():
        print(f"[boss-wreck] {boss} {gw}x{gh} tiles, {n} unique (of {len(TILE_IDS)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
