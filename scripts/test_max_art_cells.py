#!/usr/bin/env python3
"""No cell of a MAX Will art outlives the art (#2005).

On an Analogue Pocket, after Wolfkin's MAX a white diagonal blade stayed on
the floor below-left of him. That was the L1/L2 Sword Dive's claw scar: it is
drawn in OBJ 32/33 with SPR_FX_SWING, and when the art ended the copy into
32..35 cleared only cells holding one of the art's own four tiles (200..203),
so in a room whose entity pass never reached cell 32 the scar stayed until the
next room.

For every hero and every art level (L1..L4), cast the MAX and end it in each
way it can end: normally, against a wall, under a hit, through the Pack, by
the room-change abort, in a crowd that makes the line cap hide cells, and
with every cell of the arts' range (24..35) hidden as the cap hides them on
every frame, so the art always ends on a build whose cap hid its cells. The
arts end in the combat tick, outside room_draw's guarded build: a hidden cell
they parked with y 0 alone came back with the next oam_cap_restore.
Then clear the room and let it settle: no OBJ cell past the hero's four may
still be on screen.
"""
import sys

from test_will_max import (
    ENTITIES, ENTITY_SIZE, LEVEL_OFFSET, MAXWILL_OFFSET, PLAYER, SCREEN,
    addr, boot, clear_arena,
)
from test_wolfkin_max_dive_spin import LIVE, MODE, arm, crawler, hostile_shot

ABORT = addr("_picsean_vortex_abort")
VORTEX = addr("_picsean_vortex_ticks")   # Picsean's Tide Vortex, and any art
CAP_HID = addr("_oam_cap_hid_y")
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
CASES = ("end", "wall", "hit", "pack", "room", "crowd", "caphid")
SCREEN_INVENTORY = 9
SHADOW = addr("_shadow_OAM")
CAP_HIDDEN = addr("_oam_cap_hidden")


def live(pb):
    return pb.memory[MODE] or pb.memory[LIVE] or pb.memory[VORTEX]


def leftovers(pb):
    m = pb.memory
    out = []
    for k in range(4, 40):
        y, x, tile = m[0xFE00 + k * 4], m[0xFE01 + k * 4], m[0xFE02 + k * 4]
        if 0 < y < 160 and 0 < x < 168:
            out.append((k, y, x, tile))
    return out


def run(pb, level, case):
    """Cast at level, end it as case says. Returns (cells left, cap hid)."""
    arm(pb, x=24 if case == "wall" else 80, y=64)
    pb.memory[PLAYER + MAXWILL_OFFSET] = level
    pad = "left" if case == "wall" else "right"
    if case == "crowd":
        # Twelve one-cell bodies on the hero's row: with his two cells and
        # the art's the cap has more than ten to a line to hide.
        for s in range(4, 16):
            crawler(pb, s, 8 + (s - 4) * 12, 64)
    pb.button_press(pad)
    pb.button_press("a")
    started = False
    cap_hid = 0
    for f in range(1200):
        pb.tick()
        started |= bool(live(pb))
        if any(pb.memory[CAP_HID + k] for k in range(4, 40)):
            cap_hid = 1
        if case == "hit" and f == 6:
            hostile_shot(pb, 20, pb.memory[PLAYER + 9], pb.memory[PLAYER + 11])
        if case == "pack" and f == 8:
            pb.button_release("a")
            pb.button_release(pad)
            pb.button_press("start")
            pb.tick(4)
            pb.button_release("start")
            for _ in range(60):
                pb.tick()
                if pb.memory[SCREEN] == SCREEN_INVENTORY:
                    break
            assert pb.memory[SCREEN] == SCREEN_INVENTORY, "Pack did not open"
            pb.tick(20)
            pb.button_press("b")
            pb.tick(4)
            pb.button_release("b")
            for _ in range(120):
                pb.tick()
                if pb.memory[SCREEN] == 5:
                    break
            assert pb.memory[SCREEN] == 5, "Pack did not close"
        if case == "room" and f == 8:
            pb.memory[ABORT] = 1
        if case == "caphid":
            # Hide every lit cell of the arts' range as the line cap does
            # (y 0, its y kept for oam_cap_restore), so the art always ends
            # on a build whose cap hid its cells.
            for k in range(24, 36):
                y = pb.memory[SHADOW + k * 4]
                if y:
                    pb.memory[CAP_HID + k] = y
                    pb.memory[SHADOW + k * 4] = 0
                    pb.memory[CAP_HIDDEN] = 1
        if f > 8 and not live(pb):
            break
    assert started, f"L{level} {case}: the art never started"
    assert not live(pb), f"L{level} {case}: the art never ended"
    # Let go and let a last ordinary shot (fired as A is released) leave
    # with the rest of the room, then settle an empty room.
    pb.button_release("a")
    pb.button_release(pad)
    pb.tick(8)
    clear_arena(pb)
    pb.tick(30)
    # The room director may send a new body in meanwhile (Picsean's vortex
    # is long): judge only a room with no active entity in it.
    for _ in range(8):
        if not any(pb.memory[ENTITIES + i * ENTITY_SIZE + 1] & 1
                   for i in range(32)):
            return leftovers(pb), cap_hid
        for i in range(32 * ENTITY_SIZE):
            pb.memory[ENTITIES + i] = 0
        pb.tick(30)
    raise AssertionError(f"L{level} {case}: the room never stayed empty")


def main():
    heroes = [int(a) for a in sys.argv[1:]] or range(5)
    bad = []
    for hero in heroes:
        pb = boot(hero)
        crowd_hid = 0
        failed = len(bad)
        for level in (1, 2, 3, 4):
            for case in CASES:
                cells, hid = run(pb, level, case)
                if case == "crowd":
                    crowd_hid |= hid
                if cells:
                    bad.append(f"{HEROES[hero]} L{level} {case}: {cells}")
                    print(f"  FAIL {HEROES[hero]} L{level} {case}: {cells}")
        pb.stop(save=False)
        if len(bad) > failed:
            continue
        # The crowd case must really have made the cap hide something.
        assert crowd_hid, f"{HEROES[hero]}: the crowd never made the cap hide a cell"
        print(f"  ok  {HEROES[hero]}: no cell outlives the art "
              f"({4 * len(CASES)} casts, the cap hid cells in the crowd)")
    assert not bad, "MAX art cells left on screen:\n" + "\n".join(bad)
    print("PASS test_max_art_cells")


if __name__ == "__main__":
    main()
