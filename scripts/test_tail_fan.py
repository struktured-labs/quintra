#!/usr/bin/env python3
"""ROM contract (#214, #799): Sauran's Tail Spike is a short, wide fan.

One A press from Sauran's own Tail Spike spawns three spikes: the authored
blow along the aim, and one on each neighbouring diagonal at half damage,
rounded up. test_surge.py pins the fan under Surge; this pins the plain shot:

  * aimed right: centre (+x, 0), sides (+x, +y) and (+x, -y);
  * aimed up: centre (0, -y), sides (+x, -y) and (-x, -y);
  * side damage is ceil(centre / 2);
  * Vespine's Stinger, the other short spike, does not fan;
  * a Sauran carrying another A weapon does not fan (the fan is the Tail
    Spike's, not the class's).
"""
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

SAURAN, VESPINE = 1, 4
P_CLASS, P_X, P_Y, P_IFRAMES, P_STARTER, P_COOLDOWN = 0, 9, 11, 15, 21, 22
E_VX, E_VY, E_DMG = 10, 11, 26
ROOM_TILES = 20 * 17


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


PL, EN, TM, SCREEN = map(addr, ("_player", "_entities", "_room_tilemap",
                                "_loop_current_screen"))


def s8(v):
    return v - 256 if v > 127 else v


def sign(v):
    return (v > 0) - (v < 0)


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def player_shots(pb):
    return [EN + i * 28 for i in range(32)
            if pb.memory[EN + i * 28] == 1 and pb.memory[EN + i * 28 + 1] & 0x10]


def boot(class_id):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    for _ in range(class_id):
        pb.button("down")
        for _ in range(16):
            pb.tick()
    pb.button("a")
    for _ in range(80):
        pb.tick()
    assert pb.memory[SCREEN] == 5 and pb.memory[PL + P_CLASS] == class_id, (
        f"could not enter a live class-{class_id} room")
    return pb


def clear_room(pb):
    """No bodies, open floor, hero mid-room: nothing blocks or eats a spike."""
    for _ in range(2):
        for i in range(32 * 28):
            pb.memory[EN + i] = 0
        for i in range(ROOM_TILES):
            pb.memory[TM + i] = 1
        put16(pb, PL + P_X, 72)
        put16(pb, PL + P_Y, 64)
        pb.memory[PL + P_IFRAMES] = 30
        pb.tick()


def fire(pb, aim):
    """Hold the aim, tap A; return [(sx, sy, damage)] of the new shots."""
    clear_room(pb)
    pb.memory[PL + P_COOLDOWN] = 0
    pb.button_press(aim)
    for _ in range(2):
        pb.tick()
    pb.button_press("a")
    shots = []
    for _ in range(6):
        pb.tick()
        shots = player_shots(pb)
        if shots:
            break
    pb.button_release("a")
    pb.button_release(aim)
    out = sorted((sign(s8(pb.memory[e + E_VX])), sign(s8(pb.memory[e + E_VY])),
                  pb.memory[e + E_DMG]) for e in shots)
    for _ in range(60):          # let the spikes expire before the next case
        if not player_shots(pb):
            break
        pb.tick()
    return out


def check_fan(shots, centre_dir, side_dirs, label):
    assert len(shots) == 3, f"{label}: want 3 spikes, got {shots}"
    full = max(d for _, _, d in shots)
    centre = [(x, y) for x, y, d in shots if d == full]
    sides = sorted((x, y) for x, y, d in shots if d != full)
    half = (full + 1) // 2
    assert centre == [centre_dir], f"{label}: centre blow {centre}, want {centre_dir}"
    assert sides == sorted(side_dirs), f"{label}: side spikes {sides}, want {side_dirs}"
    assert all(d in (full, half) for _, _, d in shots) and \
        sorted(d for _, _, d in shots) == sorted([full, half, half]), \
        f"{label}: damage {[d for _, _, d in shots]}, want {full} and two of {half}"
    print(f"[tail-fan] {label}: centre {centre_dir} {full} dmg, sides {sides} {half} dmg")


def main():
    pb = boot(VESPINE)
    try:
        stinger = pb.memory[PL + P_STARTER]
        shots = fire(pb, "right")
        assert len(shots) == 1, f"Vespine's Stinger fanned: {shots}"
        print(f"[tail-fan] Vespine Stinger: one spike {shots}")
    finally:
        pb.stop(save=False)

    pb = boot(SAURAN)
    try:
        check_fan(fire(pb, "right"), (1, 0), [(1, 1), (1, -1)], "Sauran aimed right")
        check_fan(fire(pb, "up"), (0, -1), [(1, -1), (-1, -1)], "Sauran aimed up")
        tail = pb.memory[PL + P_STARTER]
        assert tail != stinger, "Sauran and Vespine share one starter weapon"
        pb.memory[PL + P_STARTER] = stinger
        shots = fire(pb, "right")
        assert len(shots) == 1, f"a Sauran carrying the Stinger fanned: {shots}"
        print(f"[tail-fan] Sauran with the Stinger: one spike {shots}")
    finally:
        pb.stop(save=False)
    print("[tail-fan] PASS Tail Spike fans three ways; nothing else does")
    return 0


if __name__ == "__main__":
    sys.exit(main())
