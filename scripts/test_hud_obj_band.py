#!/usr/bin/env python3
"""Live-ROM: sprites never draw over the bottom HUD row (#760).

The HUD is the window at WY = 136, and the CGB window cannot cover OBJ, so a
body at the camera's bottom edge painted its feet over the hearts and digits.
game/loop.c turns OBJ off for the band (LY = 135 STAT interrupt, restored at
VBlank; render/obj_band.h).

Fixture: a frozen coin parked at world y 134 in the opening room. The coin's
art fills the top half of its 16-px sprite, so its pixels land on screen rows
134-140, five of them inside the band.

  * The band (rows 136-143) shows the window and nothing else. Every window
    pixel's expected (palette, colour index) is decoded from the 0x9C00 map,
    its attributes and the tile data; each such key must show one single
    screen colour across the band. A sprite pixel breaks that.
  * The coin's pixels on rows 134-135, just above the band, still draw, so
    the cut does not hide OBJ for the whole frame.
  * Negative control: with the LYC interrupt source off, the same frame fails
    the band check, so the check can see the bug.
  * The band cut never leaves OBJ off across a frame: at every frame
    boundary OBJ is on, or the cut is pending its VBlank restore.
"""
import sys

from test_performance import EN, PL, addr, boot_room, put32

WY, LCDC, STAT, LYC = 0xFF4A, 0xFF40, 0xFF41, 0xFF45
BAND = 136
CUT_LYC = 134            # render/obj_band.h: LYC marks a pending cut


def tile_row(pb, bank, tile, row, signed):
    if signed:
        base = 0x9000 + (tile - 256 if tile > 127 else tile) * 16
    else:
        base = 0x8000 + tile * 16
    lo = pb.memory[bank, base + row * 2]
    hi = pb.memory[bank, base + row * 2 + 1]
    return [((lo >> (7 - b)) & 1) | (((hi >> (7 - b)) & 1) << 1) for b in range(8)]


def window_keys(pb):
    """Expected (palette, colour index) for each band pixel, from VRAM."""
    signed = not (pb.memory[LCDC] & 0x10)
    keys = []
    for y in range(8):
        line = []
        for cx in range(20):
            t = pb.memory[0, 0x9C00 + cx]
            a = pb.memory[1, 0x9C00 + cx]
            r = 7 - y if a & 0x40 else y
            px = tile_row(pb, (a >> 3) & 1, t, r, signed)
            if a & 0x20:
                px = px[::-1]
            line += [(a & 7, c) for c in px]
        keys.append(line)
    return keys


def band_violations(pb):
    img = pb.screen.ndarray
    keys = window_keys(pb)
    seen = {}
    for y in range(8):
        for x in range(160):
            seen.setdefault(keys[y][x], set()).add(tuple(img[BAND + y, x][:3]))
    return {k: v for k, v in seen.items() if len(v) > 1}


def settled_band_violations(pb, frames=8):
    """band_violations on the first frame whose window VRAM did not change
    while it was drawn. The check compares the picture with VRAM read after
    the frame, so a HUD gauge step landing inside that frame reads as a
    two-colour window pixel that no sprite drew (#924)."""
    for _ in range(frames):
        before = window_keys(pb)
        pb.tick()
        if window_keys(pb) == before:
            return band_violations(pb)
    raise AssertionError("window VRAM changed on every sampled frame")


def park_pickup(pb, x, y):
    ep = EN + 20 * 28
    m = pb.memory
    for k in range(28):
        m[ep + k] = 0
    m[ep] = 3
    m[ep + 1] = 0x03
    put32(pb, ep + 2, x << 8)
    put32(pb, ep + 6, y << 8)
    m[ep + 12] = 35
    m[ep + 13] = 5
    m[ep + 14] = 1
    m[ep + 16] = 200
    m[ep + 17] = 1          # coin
    m[ep + 24] = 0x40       # visit-persist: no expiry mid-check
    m[ep + 27] = 1
    return ep


def main():
    pb = boot_room()
    try:
        assert pb.memory[WY] == BAND and pb.memory[LCDC] & 0x20, "fixture: no bottom HUD"
        assert pb.memory[LYC] == BAND - 1 and pb.memory[STAT] & 0x40, \
            f"LY=135 STAT source not armed (LYC {pb.memory[LYC]}, STAT {pb.memory[STAT]:#x})"
        # Park the coin across the room from the hero so it is not collected.
        px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
        x = 24 if px > 80 else 120
        park_pickup(pb, x, 134)
        for _ in range(5):
            pb.tick()
        bad = settled_band_violations(pb)
        oam_y = [pb.memory[0xFE00 + i * 4] - 16 for i in range(40)]
        over = [y for y in oam_y if y < BAND and y + 16 > BAND]
        assert over, f"fixture: no OBJ crosses the band (OAM y {sorted(set(oam_y))[:12]})"
        assert not bad, f"sprite pixels in the HUD band: {list(bad.items())[:3]}"
        print(f"[obj-band] PASS band shows only the window ({len(over)} OBJ cross it)")
        # The coin's own pixels on rows 134-135, just above the band.
        above = pb.screen.ndarray[134:136, x - 8:x][:, :, :3]
        floor = pb.screen.ndarray[128:130, x - 8:x][:, :, :3]
        assert (above != floor).any() and len({tuple(p) for r in above for p in r}) > 1, \
            "the sprite above the band did not draw"
        print("[obj-band] PASS the sprite still draws above the band")

        # Negative control: no LYC source, no cut.
        pb.memory[STAT] = 0x00
        for _ in range(3):
            pb.tick()
        bad = band_violations(pb)
        assert bad, "negative control: band check cannot see an uncut sprite"
        pb.memory[STAT] = 0x40
        for _ in range(2):
            pb.tick()
        assert not settled_band_violations(pb), "cut did not resume after re-arming"
        print("[obj-band] PASS negative control sees the uncut sprite")

        # The cut never outlives a frame: PyBoy's frame ends after the VBlank
        # restore, so OBJ is on and no cut is pending at every boundary.
        for _ in range(60):
            pb.tick()
            assert pb.memory[LCDC] & 0x02 and pb.memory[LYC] == BAND - 1, \
                f"OBJ off across a frame (LCDC {pb.memory[LCDC]:#x}, LYC {pb.memory[LYC]})"
        print("[obj-band] PASS OBJ restored every VBlank")
    finally:
        pb.stop(save=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
