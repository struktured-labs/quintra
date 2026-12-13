#!/usr/bin/env python3
"""A Worldglass shift leaves the field in its own reality's colours (#304).

The closing shear animation ended on its transition palette and nothing
reloaded the field's, so after any shift the whole Riftwild sat in one cyan
ramp. The first thing to reload the room palettes then looked like a flash
of wrong colours: Vespine's max Will washes floor and wall, and the wash
ending put the real Hollow colours back.

Checks the five room BG palettes against the tables in riftwild_phase.c:
after a shift into Hollow, through and after a Vespine max Will there, and
after the shift back to Waking.

The wash itself is checked too. Its floor colour 0 is BGR555(2,5,0); the
old BGR555 macro let SDCC sign-extend one-byte values, so the ROM held
0xFFA2 and every Vespine max Will flashed the floor bright cyan.
"""
import re
from pathlib import Path

import test_riftwild_landmarks as L
import test_will_max as wm
from test_overworld import EN, PL, RS, addr
from test_riftwild_phase import HOLLOW_BIT, RIFTWILD_SHADOW, WAYGEAR_OWNED

ROOT = Path(__file__).resolve().parent.parent
BG_SHADOW = addr("_palette_bg_shadow")
VEIL = addr("_palette_veil")   # #1029 LCD-on rebuild
MAXFX_LIVE = addr("_will_maxfx_live")
VESPINE = 4
FLOOR, WALL = 0, 1
ZONE_GROUND_SLOT = (2, 0, 0, 0, 0, 3)   # riftwild_phase.c zone_ground_slot


def table(name):
    """A `static const u16 name[5][4]` of BGR555(r,g,b) from riftwild_phase.c."""
    src = (ROOT / "src/game/riftwild_phase.c").read_text()
    body = src.split(f"{name}[5][4] = {{", 1)[1].split("};", 1)[0]
    colours = [int(r) | (int(g) << 5) | (int(b) << 10)
               for r, g, b in re.findall(r"BGR555\((\d+),\s*(\d+),\s*(\d+)\)", body)]
    assert len(colours) == 20, f"{name}: {len(colours)} colours"
    return [colours[i * 4:i * 4 + 4] for i in range(5)]


def wash(name):
    """A max-Will BG wash from will_maxfx.c: (floor colours, wall colours)."""
    src = (ROOT / "src/game/will_maxfx.c").read_text()
    body = src.split(f"{name}[8] = {{", 1)[1].split("};", 1)[0]
    colours = [int(r) | (int(g) << 5) | (int(b) << 10)
               for r, g, b in re.findall(r"BGR555\((\d+),\s*(\d+),\s*(\d+)\)", body)]
    assert len(colours) == 8
    return colours[:4], colours[4:]


def expected(pb, hollow):
    pal = table("hollow_palettes" if hollow else "waking_palettes")
    zone = pb.memory[RS + 18] // 6
    ground = pal[ZONE_GROUND_SLOT[zone] if zone < 6 else 0][0]
    return [[ground] + row[1:] for row in pal]


def shown(pb):
    return [[pb.memory[BG_SHADOW + s * 8 + c * 2]
             | (pb.memory[BG_SHADOW + s * 8 + c * 2 + 1] << 8)
             for c in range(4)] for s in range(5)]


def vespine_in_riftwild():
    pb = wm.boot(VESPINE)
    pb.memory[L.RS + 1] = L.STAGE_BOSS_ROOM[0]
    pb.memory[L.RS + 11] = 1
    pb.memory[L.LARGE] = 0
    pb.memory[L.WORLD_W], pb.memory[L.WORLD_H] = 160, 136
    pb.memory[L.CAMERA_X] = pb.memory[L.CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    pb.memory[L.TM + 16 * L.ROOM_W + 9] = 3
    pb.memory[L.TM + 16 * L.ROOM_W + 10] = 3
    clear_hostiles(pb)
    L.exit_at(pb, 72, 120)
    assert pb.memory[RS + 17] == 1, "did not reach the Riftwild"
    pb.memory[PL + WAYGEAR_OWNED] |= 1 << 3
    calm(pb, 60)
    return pb


def shift(pb):
    """Press the Worldglass chord and let the whole transaction finish.

    The reality bit flips as the LCD goes off; the field is then rebuilt
    (well over a second of emulated frames) before the 28-frame closing
    shear. Wait for the flip, then for the LCD to be back on, then past the
    closing shear, instead of a fixed count.
    """
    before = pb.memory[RS + RIFTWILD_SHADOW] & HOLLOW_BIT
    pb.button_press("select")
    pb.button_press("b")
    pb.tick()
    pb.button_release("select")
    pb.button_release("b")
    flipped = False
    for _ in range(600):
        pb.memory[PL + 15] = 120
        pb.tick()
        if (pb.memory[RS + RIFTWILD_SHADOW] & HOLLOW_BIT) != before:
            flipped = True
        if flipped and pb.memory[0xFF40] & 0x80 and not pb.memory[VEIL]:
            break
    assert flipped, "the Worldglass chord did not shift"
    calm(pb, 60)


def clear_hostiles(pb):
    for slot in range(32):
        if pb.memory[EN + slot * 28] == 2:
            pb.memory[EN + slot * 28] = pb.memory[EN + slot * 28 + 1] = 0


def calm(pb, frames):
    for _ in range(frames):
        pb.memory[PL + 15] = 120
        pb.tick()


def max_will(pb, want):
    """Fire Vespine's MAX; only floor and wall may leave `want`, and only
    while the effect is live."""
    clear_hostiles(pb)
    calm(pb, 30)
    pb.memory[wm.PLAYER + wm.WILL_OFFSET] = 90
    pb.memory[wm.PLAYER + wm.LEVEL_OFFSET] = 1
    pb.memory[addr("_picsean_vortex_slow_charge")] = 0
    pb.button_press("right")
    pb.button_press("a")
    fired = washed = False
    # Vespine washes venom green on the cast and magenta on the rupture.
    washes = [wash("wash_venom"), wash("wash_magenta")]
    seen_washes = set()
    for _ in range(240):
        pb.memory[PL + 15] = 120
        pb.tick()
        if not fired and pb.memory[wm.PLAYER + wm.LEVEL_OFFSET] == 0:
            fired = True
            pb.button_release("a")
            pb.button_release("right")
        now = shown(pb)
        for slot in range(5):
            if now[slot] == want[slot]:
                continue
            assert fired and slot in (FLOOR, WALL), (
                f"BG palette {slot} left the field's colours: {now[slot]}")
            # The wash is the authored venom green, colour for colour. Its
            # floor colour 0, BGR555(2,5,0), used to reach the ROM as 0xFFA2:
            # the whole floor flashed bright cyan for the length of the wash.
            authored = [w[0 if slot == FLOOR else 1] for w in washes]
            assert now[slot] in authored, (
                f"max-Will wash palette {slot} is {now[slot]}, authored {authored}")
            seen_washes.add(authored.index(now[slot]))
            washed = True
        if fired and washed and not pb.memory[MAXFX_LIVE] and now == want:
            break
    pb.button_release("a")
    pb.button_release("right")
    assert fired, "MAX did not fire"
    assert seen_washes == {0, 1}, f"expected both washes, saw {seen_washes}"
    assert shown(pb) == want, "the field's colours did not come back after the wash"


def main():
    pb = vespine_in_riftwild()
    try:
        shift(pb)
        assert pb.memory[RS + RIFTWILD_SHADOW] & HOLLOW_BIT, "no shift into Hollow"
        hollow = expected(pb, True)
        assert shown(pb) == hollow, (
            f"after the shift Hollow is not in Hollow colours: {shown(pb)[0]} "
            f"want {hollow[0]}")
        max_will(pb, hollow)
        shift(pb)
        assert not pb.memory[RS + RIFTWILD_SHADOW] & HOLLOW_BIT, "no shift back"
        waking = expected(pb, False)
        assert shown(pb) == waking, (
            f"after the shift back Waking is not in Waking colours: "
            f"{shown(pb)[0]} want {waking[0]}")
        max_will(pb, waking)
    finally:
        pb.stop(save=False)
    print("[shift-palettes] PASS Hollow and Waking both wear their own colours "
          "after a Worldglass shift, through and after Vespine's max Will")


if __name__ == "__main__":
    main()
