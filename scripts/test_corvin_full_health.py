#!/usr/bin/env python3
"""ROM contract (#214 gap 7): the glass cannon's full-health reward.

Wolfkin's full-health reward is the sword beam. Corvin's is a harder
Featherbarb: at full HP his A shot carries one more damage than at any
lower HP. Drives the real room.c A path and reads the spawned feather.
"""
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
CORVIN = 2
# player_state_t offsets (player.h): hp_max 1, hp 2, will_charge 42,
# will_level 48. A banked Will tier makes A fire the MAX, not the feather.
WILL_CHARGE, WILL_LEVEL = 42, 48


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


PL, EN, SCREEN, DIRECTOR_KIND = map(addr, (
    "_player", "_entities", "_loop_current_screen", "_room_encounter_kind"))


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
    for _ in range(120):
        pb.memory[DIRECTOR_KIND] = 0
        pb.tick()
    return pb


def clear(pb):
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.memory[PL + WILL_CHARGE] = 0
    pb.memory[PL + WILL_LEVEL] = 0


def feather_damage(pb, hp):
    """Fire one A shot at the given HP; return the new shot's damage."""
    clear(pb)
    for _ in range(40):                  # let the fire cooldown run out
        pb.memory[DIRECTOR_KIND] = 0
        pb.tick()
    clear(pb)
    pb.memory[PL + 2] = hp
    pb.button_press("a")
    found = None
    for _ in range(3):
        pb.memory[PL + 2] = hp
        pb.memory[PL + WILL_LEVEL] = 0
        pb.tick()
        for s in range(32):
            base = EN + s * 28
            if pb.memory[base] and pb.memory[base + 26]:
                found = pb.memory[base + 26]
                break
        if found is not None:
            break
    pb.button_release("a")
    for _ in range(4):
        pb.tick()
    assert found is not None, f"no feather spawned at hp {hp}"
    return found


def main():
    pb = boot(CORVIN)
    try:
        hp_max = pb.memory[PL + 1]
        full = feather_damage(pb, hp_max)
        hurt = feather_damage(pb, hp_max - 1)
        low = feather_damage(pb, 1)
    finally:
        pb.stop(save=False)
    cases = [
        ("full-HP feather is one harder", full, hurt + 1),
        ("a single missing half-heart loses it", hurt, low),
        ("base feather is Featherbarb 3 + ATK 2", hurt, 5),
    ]
    bad = [c for c in cases if c[1] != c[2]]
    for label, got, want in cases:
        print(f"[corvin-full-health] {label}: {got} (want {want}) "
              f"{'ok' if got == want else 'FAIL'}")
    if bad:
        return 1
    print(f"[corvin-full-health] PASS Corvin full HP {hp_max}: feather "
          f"{full}, hurt {hurt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
