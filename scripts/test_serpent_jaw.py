#!/usr/bin/env python3
"""Briar Crown (#1467) shows its bloom exactly while it can be hurt, and the
hedge matches the crown."""
from pathlib import Path

from PIL import Image

from test_boss_identity import addr, enter_boss
from quintra_vram import vram

ART = Path("/opt/cursor/artifacts")
# #1726: obsidian, emerald, gold.
VERDANT = bytes([0x00, 0x00, 0x02, 0x19, 0xE5, 0x2E, 0x5F, 0x23])


BEADS = bytes.fromhex("00003c00423c5a245a24423c3c000000000000003c00423c423c3c0000000000")  # briar_minis.c bead_tiles


def hood(pb):
    found = []
    for i in range(4, 16):
        base = 0xFE00 + i * 4
        y, x, tile, prop = (pb.memory[base + k] for k in range(4))
        if not (y and x):
            continue
        bank = prop & 0x08
        if bank == 0 and 40 <= tile <= 51:
            found.append(0)
        elif bank and 128 <= tile <= 139:
            found.append(8)
    return found


def pal_slot(pb, reg, data, slot):
    raw = bytearray()
    for index in range(slot * 8, slot * 8 + 8):
        pb.memory[reg] = index
        raw.append(pb.memory[data])
    return bytes(raw)


def main():
    pb, boss = enter_boss(1, keep_open=True)
    ART.mkdir(parents=True, exist_ok=True)
    closed = hood(pb)
    assert closed and set(closed) == {0}, f"idle hood is not the bank-0 head: {closed}"
    pb.screen.image.save(ART / "serpent-after-closed.png")

    bloom = addr("_br_bloom")
    # The old cobra opened on the charge; the crown stays shut through it.
    pb.memory[boss + 15] = 1
    for _ in range(8):
        pb.tick(1, render=True, sound=False)
    charged = hood(pb)
    assert charged and set(charged) == {0}, f"the crown opened on the charge: {charged}"
    pb.memory[boss + 15] = 0
    pb.memory[boss + 11] = 0

    pb.memory[bloom] = 20
    for _ in range(4):
        pb.tick(1, render=True, sound=False)
    opened = hood(pb)
    assert opened and set(opened) == {8}, f"the bloom did not open the crown: {opened}"
    pb.screen.image.save(ART / "serpent-after-open.png")

    for _ in range(24):
        pb.tick(1, render=True, sound=False)
    assert pb.memory[bloom] == 0, "the bloom did not run out"
    shut = hood(pb)
    assert shut and set(shut) == {0}, f"the crown stayed open after its bloom: {shut}"

    bg = pal_slot(pb, 0xFF68, 0xFF69, 6)
    obj = pal_slot(pb, 0xFF6A, 0xFF6B, pb.memory[boss + 13])
    assert bg == VERDANT, f"coil palette {bg.hex()} is not the Verdant boss ramp"
    assert obj == VERDANT, f"hood palette {obj.hex()} drifted from the coil"

    pb.memory[0xFF40] &= 0x7F
    idle = bytes(vram(pb, 0, 0x8000 + 40 * 16, 0x8000 + 52 * 16))
    jaw = bytes(vram(pb, 1, 0x8000 + 128 * 16, 0x8000 + 140 * 16))
    forbidden = bytes(vram(pb, 1, 0x8000 + 40 * 16, 0x8000 + 56 * 16))
    food = bytes(vram(pb, 1, 0x8000 + 140 * 16, 0x8000 + 142 * 16))
    beads = bytes(vram(pb, 1, 0x8000 + 142 * 16, 0x8000 + 144 * 16))   # #2061's minis
    differ = sum(a != b for a, b in zip(idle, jaw))
    pb.stop(save=False)
    assert differ > 8, f"the bloom matches the shut crown ({differ} bytes)"
    assert forbidden != jaw[: len(forbidden)], "jaw was uploaded over bank-1 tiles 40..55"
    assert any(food[:16]) and any(food[16:]), "the food's two frames (140, 141) are missing"
    # Tiles 142..143 are the minis' beads (#2061): intact, so neither upload
    # ran past the food.
    assert beads == BEADS, "tiles 142..143 are not the minis' beads: an upload ran past 141"
    print(f"serpent jaw ok, vram bytes differ {differ}")


if __name__ == "__main__":
    main()
