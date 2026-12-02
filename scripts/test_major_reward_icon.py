#!/usr/bin/env python3
"""#313: the major-reward icon is held centred above the hero's head.

The ceremony icon (OAM 39) used to end one pixel above the 16x16 hero, so it
merged into Vespine's antennae and the raised claim hands and read as beside
the head. Claim a Rift Sigil as Wolfkin and Vespine, in Crystal Caverns and
Bloodmoon, and measure the OAM: 8x8 objects, icon centred on the hero, with a
clear 3-4 px gap (the bob moves it by one pixel).
"""
import re
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, EN, SCREEN, WARP, TIMER = map(addr, (
    "_run_state", "_player", "_entities", "_loop_current_screen",
    "_title_stage_warp", "_room_major_reward_pending"))
SCREEN_ROOM = 5
ENTITY = 28
MAX_SLOTS = 32
ENT_PICKUP = 3
PICKUP_RIFT_SIGIL = 11
SPR_ITEM_RIFT_SIGIL = 151
OAM_ICON = 39
CLASS_NAMES = {0: "wolfkin", 4: "vespine"}


def press(pb, button, held=4, released=6):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def oam(pb, slot):
    return tuple(pb.memory[0xFE00 + slot * 4 + k] for k in range(4))


def claim(stage, class_id):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        pb.tick(240)
        press(pb, "start")
        pb.tick(40)
        for _ in range(class_id):
            press(pb, "down")
            pb.tick(10)
        pb.memory[WARP] = stage
        press(pb, "a")
        for _ in range(400):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[SCREEN] == SCREEN_ROOM, "warp never reached a room"
        pb.tick(120)
        for i in range(MAX_SLOTS):
            e = EN + i * ENTITY
            if pb.memory[e] in (1, 2):      # shots and enemies
                pb.memory[e] = pb.memory[e + 1] = 0
        px = pb.memory[PL + 9] | pb.memory[PL + 10] << 8
        py = pb.memory[PL + 11] | pb.memory[PL + 12] << 8
        e = EN + 20 * ENTITY
        for k in range(ENTITY):
            pb.memory[e + k] = 0
        pb.memory[e] = ENT_PICKUP
        pb.memory[e + 3], pb.memory[e + 4] = (px + 5) & 0xFF, (px + 5) >> 8
        pb.memory[e + 7], pb.memory[e + 8] = (py + 8) & 0xFF, (py + 8) >> 8
        pb.memory[e + 12] = SPR_ITEM_RIFT_SIGIL
        pb.memory[e + 13] = 6
        pb.memory[e + 17] = PICKUP_RIFT_SIGIL
        pb.memory[e + 25] = 0x66
        pb.memory[e + 1] = 0x07
        for _ in range(60):
            pb.tick()
            if pb.memory[TIMER]:
                break
        assert pb.memory[TIMER], "Rift Sigil pickup did not start the ceremony"
        gaps = set()
        for _ in range(40):         # spans both bob phases
            pb.tick()
            assert not (pb.memory[0xFF40] & 0x04), "ceremony runs in 8x16 OBJ mode"
            hero, icon = oam(pb, 0), oam(pb, OAM_ICON)
            assert icon[2] == SPR_ITEM_RIFT_SIGIL, f"icon tile is {icon[2]}"
            hx, hy = hero[1] - 8, hero[0] - 16
            ix, iy = icon[1] - 8, icon[0] - 16
            assert ix + 4 == hx + 8, (
                f"icon centre x {ix + 4} is not the hero centre {hx + 8}")
            gaps.add(hy - (iy + 8))
        return gaps
    finally:
        pb.stop(save=False)



def main():
    for stage in (0, 7):
        for class_id in (0, 4):
            gaps = claim(stage, class_id)
            assert gaps and min(gaps) >= 3 and max(gaps) <= 5, (
                f"stage {stage + 1} {CLASS_NAMES[class_id]}: icon gap {sorted(gaps)}"
                " px, want 3..5 above the head")
            print(f"[reward-icon] stage {stage + 1} {CLASS_NAMES[class_id]}: "
                  f"centred, gap {sorted(gaps)} px")
    print("[reward-icon] PASS ceremony icon is held centred above the head")


if __name__ == "__main__":
    main()
