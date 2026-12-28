#!/usr/bin/env python3
"""Picsean's Tide Vortex does not draw over an enemy or a shot (#1965).

Its twelve arms own OAM cells 24..35, and the entity pass before it hands out
cells from 4 up: with a Colossus on the screen and bullets in the air, an enemy
landed in those cells for frame after frame, and an arm was written over it.
A live crawler was seen in 3 of 59 frames.

In a room: a crawler that stands still, twenty harmless bullets on lines of
their own that fill the cells before it, and a cast vortex. Every enemy and
bullet the entity pass drew must still be in OAM after the arms, the crawler
must show in most frames, and the arms must show as well.

  uv run --with pyboy python scripts/test_vortex_leaves_enemies.py
"""
from test_picsean_tide_vortex import arm, fire_max
from test_will_max import PLAYER, addr, boot, clear_arena, put16

EN = addr("_entities")
TICKS, WX, WY = (addr(f"_{n}") for n in ("picsean_vortex_ticks", "vortex_wx", "vortex_wy"))
SHADOW, HIGH = addr("_shadow_OAM"), addr("_entity_oam_high")
DRAW = addr("_picsean_vortex_draw")
CRAWLER, FOE_TILE, SHOT_TILE = (120, 100), 20, 28
SHOTS = 24


def put(m, slot, kind, x, y, tile):
    e = EN + slot * 28
    for i in range(28):
        m[e + i] = 0
    m[e], m[e + 1] = kind, 0x07 if kind == 2 else 0x05
    for at, v in ((3, x), (7, y)):
        m[e + at], m[e + at + 1] = v & 0xFF, v >> 8
    m[e + 12], m[e + 13], m[e + 14], m[e + 16] = tile, 2, 60, 200
    m[e + 25] = 0


def main():
    pb = boot(3)
    m = pb.memory
    clear_arena(pb)
    arm(pb)
    fire_max(pb)
    before = {}

    def snap(_ctx):
        n = m[HIGH]
        before["cells"] = {k: tuple(m[SHADOW + k * 4 + i] for i in range(4)) for k in range(24, min(36, n))}
    pb.hook_register(DRAW >> 16, DRAW & 0xFFFF, snap, None)
    frames = shown = arms = lost = 0
    for _ in range(60):
        if not m[TICKS]:
            break
        m[TICKS] = max(m[TICKS], 40)
        put16(pb, PLAYER + 9, 72)
        put16(pb, PLAYER + 11, 60)
        m[PLAYER + 15] = 60
        # Two bullets a line, so that no line is over its ten.
        for k in range(SHOTS):
            put(m, k, 1, 8 + (k & 1) * 140, 8 + (k >> 1) * 10, SHOT_TILE)
        put(m, 30, 2, *CRAWLER, FOE_TILE)
        before.clear()
        pb.tick()
        if "cells" not in before:
            continue
        frames += 1
        oam = [tuple(m[SHADOW + k * 4 + i] for i in range(4)) for k in range(40)]
        shown += any(t in (FOE_TILE, FOE_TILE + 1) and y == CRAWLER[1] + 16 for y, _x, t, _p in oam)
        arms += any(t >= 200 and 0 < y < 160 for y, _x, t, _p in oam[24:36])
        for k, c in before["cells"].items():
            if 0 < c[0] < 160 and c[2] in (FOE_TILE, FOE_TILE + 1, SHOT_TILE, SHOT_TILE + 1) \
                    and not c[3] & 0x10 and oam[k][2] >= 200:
                lost += 1
    pb.stop(save=False)
    print(f"  {frames} frames: the crawler in {shown}, arms in {arms}, {lost} enemies or bullets drawn over")
    assert frames >= 40, "the vortex hardly ran"
    assert not lost, f"an arm was drawn over {lost} enemies or bullets"
    assert shown >= frames * 3 // 4, f"the crawler shows in {shown} of {frames} frames"
    assert arms >= frames // 2, f"the arms show in {arms} of {frames} frames"
    print("[vortex-leaves-enemies] PASS")


if __name__ == "__main__":
    main()
