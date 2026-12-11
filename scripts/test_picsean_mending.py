#!/usr/bin/env python3
"""ROM contract (#214): Picsean, the healer, mends more from a heart.

A half-heart pickup heals Picsean two half-hearts and every other champion
one, through the real combat_resolve -> pickup_check_player_collision path
(the same isolated last-slot heart test_heart_pickup.py uses). Her heal
still stops at max HP.
"""
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
WOLFKIN, PICSEAN = 0, 3


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


PL, EN, SCREEN, DIRECTOR_KIND = map(addr, (
    "_player", "_entities", "_loop_current_screen", "_room_encounter_kind"))


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def boot(class_id):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    press(pb, "start")
    for _ in range(30):
        pb.tick()
    for _ in range(class_id):
        press(pb, "down", released=12)
    press(pb, "a")
    for _ in range(140):
        pb.tick()
    assert pb.memory[SCREEN] == 5 and pb.memory[PL] == class_id, (
        f"could not enter a live class-{class_id} room")
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    for _ in range(120):
        pb.memory[DIRECTOR_KIND] = 0
        pb.tick()
    return pb


def heal_from_heart(pb, hp, hp_max=8):
    """Drop one half-heart under the hero at hp/hp_max; return hp after."""
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    heart = EN + 31 * 28
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    pb.memory[heart] = 3                 # ENT_PICKUP
    pb.memory[heart + 1] = 3
    put16(pb, heart + 3, px + 4)
    put16(pb, heart + 7, py + 8)
    pb.memory[heart + 14] = 1
    pb.memory[heart + 16] = 240
    pb.memory[heart + 17] = 0            # PICKUP_HEART_HALF
    pb.memory[heart + 25] = 0x66
    pb.memory[PL + 1] = hp_max
    pb.memory[PL + 2] = hp
    pb.memory[PL + 15] = 120             # no terrain hit during the pickup
    for _ in range(4):
        pb.tick()
    assert pb.memory[heart] == 0, "the heart was not collected"
    return pb.memory[PL + 2]


def main():
    cases = []
    pb = boot(WOLFKIN)
    try:
        cases.append(("Wolfkin heals one half-heart", heal_from_heart(pb, 3), 4))
    finally:
        pb.stop(save=False)
    pb = boot(PICSEAN)
    try:
        cases.append(("Picsean heals two half-hearts", heal_from_heart(pb, 3), 5))
        cases.append(("Picsean's heal stops at max HP", heal_from_heart(pb, 7), 8))
    finally:
        pb.stop(save=False)
    bad = [c for c in cases if c[1] != c[2]]
    for label, got, want in cases:
        print(f"[picsean-mending] {label}: hp {got} (want {want}) "
              f"{'ok' if got == want else 'FAIL'}")
    if bad:
        return 1
    print("[picsean-mending] PASS a heart mends Picsean 2, others 1, capped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
