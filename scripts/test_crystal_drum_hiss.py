#!/usr/bin/env python3
"""Live-ROM contract (#192): no surf-like hiss after a stage 1 room clear.

After the first Crystal Caverns mini-boss the player heard about three
seconds of soft "shh", like waves on a beach. The cause was the Crystal
explore drum kit: 15-bit noise hits on CH4 with a 156 ms decay (NR42
period 2), retriggered every 9-frame row, so they ran together into one
continuous hiss as soon as combat stopped covering CH4.

This kills the last hostile of a sealed Crystal room with a real
projectile, checks the door latch voice still plays (SFX_REWARD_UNLOCK),
then listens to CH4 for five seconds of explore music with percussion on.
Every 15-bit music hit must decay in one envelope step a volume (period
<= 1), and the drums must actually play (not silenced).
"""
import re
from pathlib import Path

from pyboy import PyBoy


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


PL, EN, SEALED, KIND, PHASE, COMPLETE, SCREEN, FORM, CONTEXT, RS = map(addr, (
    "_player", "_entities", "_room_combat_sealed",
    "_room_encounter_kind", "_room_encounter_phase",
    "_room_encounter_complete", "_loop_current_screen",
    "_music_form_step", "_music_context", "_run_state"))
NR42, NR43, NR44 = 0xFF21, 0xFF22, 0xFF23


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start"); pb.tick(30)
    pb.button("a"); pb.tick(120)
    assert pb.memory[SCREEN] == 5, "fixture did not enter gameplay"
    assert pb.memory[RS] == 0, f"expected Crystal Caverns, stage {pb.memory[RS]}"

    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.memory[KIND] = 0
    pb.memory[PHASE] = 0
    pb.memory[COMPLETE] = 0
    pb.memory[SEALED] = 1
    pb.memory[PL + 15] = 120

    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    enemy = EN + 30 * 28
    pb.memory[enemy] = 2
    pb.memory[enemy + 1] = 7
    put16(pb, enemy + 3, px + 16)
    put16(pb, enemy + 7, py)
    pb.memory[enemy + 14] = 1
    pb.memory[enemy + 17] = 0
    pb.memory[enemy + 25] = 0x88
    pb.tick()
    shot = EN + 31 * 28
    ex = pb.memory[enemy + 3] | (pb.memory[enemy + 4] << 8)
    ey = pb.memory[enemy + 7] | (pb.memory[enemy + 8] << 8)
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put16(pb, shot + 3, ex)
    put16(pb, shot + 7, ey)
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 26] = 20
    for _ in range(8):
        pb.tick()
        if pb.memory[enemy] == 0 and pb.memory[SEALED] == 0:
            break
    assert pb.memory[SEALED] == 0, "final kill did not unseal the room"

    latch = False
    for _ in range(12):
        pb.tick()
        if (pb.memory[NR42], pb.memory[NR43]) == (0xB3, 0x5A):
            latch = True
            break
    assert latch, "room clear lost its door-latch voice (SFX_REWARD_UNLOCK)"

    # The fight is over: explore music with the full drum kit, the moment
    # the player heard the hiss. Percussion starts at form step 2.
    if pb.memory[FORM] < 2:
        pb.memory[FORM] = 2
    hits = {}
    last = None
    for _ in range(300):
        pb.tick()
        cur = (pb.memory[NR42], pb.memory[NR43])
        if cur != last and pb.memory[CONTEXT] == 0:
            hits[cur] = hits.get(cur, 0) + 1
        last = cur
    pb.stop(save=False)

    music = {k: n for k, n in hits.items() if (k[0] >> 4) and not (k[0] & 0x08)}
    assert music, f"no CH4 drum hits in five seconds of explore music: {hits}"
    hiss = {k: n for k, n in music.items()
            if not (k[1] & 0x08) and (k[0] & 0x07) >= 2 and (k[0] >> 4) >= 4}
    assert not hiss, (
        "15-bit CH4 hits still decay over two envelope steps a volume "
        f"(continuous surf hiss): {hiss}")
    print(f"[crystal-drum-hiss] PASS latch voice played; explore CH4 hits "
          f"{sorted(music.items())} all decay in <= 1 step")


if __name__ == "__main__":
    main()
