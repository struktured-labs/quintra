#!/usr/bin/env python3
"""Headless contact sheet of the three basilisk tiers, captured in-game.

For each tier (Ley / Sun / Nox) the basilisk is spawned in a clear arena and
run through drift, charge and beam. Every distinct body frame (pose + facing +
palette) is cropped from the live screen and laid out at 4x, along with an
animation strip (every 2nd frame) that exposes jitter or popping.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts \
    uv run --with pyboy --with pillow python scripts/capture_basilisk_sheet.py OUT.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, PLAYER, pos, OFF_X, OFF_Y, OFF_AI2,
    ENEMY_LEYBEAM, ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK,
)
from test_will_max import put16

TIERS = (("Ley", ENEMY_LEYBEAM, 100), ("Sun", ENEMY_SUN_BASILISK, 96),
         ("Nox", ENEMY_NOX_BASILISK, 90))
VOID_OBJ6 = [(0, 0, 0), (13, 6, 20), (7, 2, 13), (20, 31, 18)]
S = 4
SPR_ENEMY_LEYBEAM_CORE = 219  # src/render/tiles.h SPR_ENEMY_LEYBEAM


def obj_palette(pb, n, colours):
    pb.memory[0xFF6A] = 0x80 | (n * 8)
    for r, g, b in colours:
        v = r | (g << 5) | (b << 10)
        pb.memory[0xFF6B] = v & 0xFF
        pb.memory[0xFF6B] = v >> 8


def oam_torn(pb):
    """1 if the live OAM holds a half-written 4x4 body block (mixed facing,
    palette or pose base), i.e. VBlank DMA copied mid-write."""
    ents = [(pb.memory[0xFE00 + k * 4 + 2], pb.memory[0xFE00 + k * 4 + 3])
            for k in range(40)]
    body = [(t, a) for t, a in ents if a & 0x08 and (176 <= t < 208 or 10 <= t < 26)]
    if len(body) < 16:
        return 0
    body = body[:16]
    props = {a for _, a in body}
    bases = {176 if 176 <= t < 192 else 192 if t >= 192 else 10 for t, _ in body}
    return int(len(props) > 1 or len(bases) > 1)


def run_tier(enemy_id, cool, frames_n=220):
    pb = boot(0)
    spawn_arena(pb)
    e = poke_enemy(pb, enemy_id, 48, 64, hp=60, timer=cool - 30)
    pb.memory[e + 12] = SPR_ENEMY_LEYBEAM_CORE  # as basilisk_setup: blank core
    pb.memory[e + 25] = 0xFF
    crops, seen, strip = [], set(), []
    torn = 0
    for i in range(frames_n):
        # Hero right of the basilisk on its row so it locks a lane and fires;
        # the second half moves the hero left to get the mirrored facing.
        hx = 128 if i < frames_n // 2 else 8
        put16(pb, PLAYER + 9, hx)
        put16(pb, PLAYER + 11, 64)
        pb.memory[PLAYER + 15] = 120
        if enemy_id == ENEMY_NOX_BASILISK:
            obj_palette(pb, 6, VOID_OBJ6)
        pb.tick()
        torn += oam_torn(pb)
        x, y = pos(pb, e, OFF_X), pos(pb, e, OFF_Y)
        im = pb.screen.image.convert("RGB")
        box = (max(0, x - 8 - 4), max(0, y - 16 - 4), x + 24 + 4, y + 16 + 4)
        c = im.crop(box)
        key = c.tobytes()
        if key not in seen:
            seen.add(key)
            crops.append((i, pb.memory[e + OFF_AI2], c))
        if i % 3 == 0:
            strip.append(c)
    pb.stop(save=False)
    return crops, strip, torn


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "tmp/basilisk_sheet.png")
    rows = []
    for name, eid, cool in TIERS:
        crops, strip, torn = run_tier(eid, cool)
        print(f"{name}: {torn} torn OAM frames")
        rows.append((name, crops[:24], strip[:24]))
    cw, ch = 40 * S, 40 * S
    w = 24 * (cw + 4) + 80
    h = sum(2 * (ch + 4) + 20 for _ in rows) + 10
    sheet = Image.new("RGB", (w, h), (40, 40, 48))
    d = ImageDraw.Draw(sheet)
    yy = 6
    for name, crops, strip in rows:
        d.text((4, yy), f"{name} unique", fill=(255, 255, 255))
        for k, (i, ph, c) in enumerate(crops):
            sheet.paste(c.resize((c.width * S, c.height * S), Image.NEAREST), (80 + k * (cw + 4), yy))
            d.text((80 + k * (cw + 4), yy + ch - 10), f"f{i} p{ph}", fill=(255, 255, 0))
        yy += ch + 4
        d.text((4, yy), f"{name} anim/3", fill=(255, 255, 255))
        for k, c in enumerate(strip):
            sheet.paste(c.resize((c.width * S, c.height * S), Image.NEAREST), (80 + k * (cw + 4), yy))
        yy += ch + 20
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print("wrote", out, sum(len(r[1]) for r in rows), "unique crops")


if __name__ == "__main__":
    main()
