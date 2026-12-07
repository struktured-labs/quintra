#!/usr/bin/env python3
"""ROM contract: leaving for a new stage takes two A presses (#282).

Walking into the village's north arch, or onto a Riftwild dungeon arch,
used to start the next stage at once; a playtester brushed the village
edge and found himself in Frost Vault. Now the transition holds and asks
"A+A GO". The first A arms it ("AGAIN"), the second A goes. Any other
press disarms it, and stepping off the gate cancels it.

Checks, on the real post-stage-3 Riftwild arch and the stage-4 village:
  * the arch holds, one A does not go, A then A goes;
  * the village north gate holds, one A does not go;
  * A then B disarms (a following single A only re-arms);
  * stepping off cancels (the question clears; back at the gate it asks
    again); then A, A leaves into the dungeon;
  * the A presses at the gate never fire the hero's weapon.

The PyBoy harness auto-confirms the gate for every other fixture; this
test keeps it with QUINTRA_KEEP_GATE=1.
"""

import os
import re
from pathlib import Path

os.environ["QUINTRA_KEEP_GATE"] = "1"

from pyboy import PyBoy  # noqa: E402
from quintra_topology import (  # noqa: E402
    STAGE_BOSS_ROOM, VILLAGE_ROOM, dungeon_entry_room)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

RS_ROOM, RS_SEED, RS_BOSSES = 1, 2, 11
RS_WORLD_MODE, RS_WORLD_SCREEN, RS_WORLD_RETURN = 17, 18, 19
WIN = 0x9C00
GATE_WORD = (84, 95, 84, 8, 85, 89)     # A + A _ G O
AGAIN_WORD = (84, 85, 84, 77, 91, 8)    # A G A I N _
ASKED, ARMED = 1, 2
ENT_PROJECTILE, ENT_ENEMY, ENT_PICKUP = 1, 2, 3
PL_FIRE_COOLDOWN = 22                   # set by every primary shot


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def main():
    run_state, player, entities, screen, tilemap, gate = map(addr, (
        "_run_state", "_player", "_entities", "_loop_current_screen",
        "_room_tilemap", "_stage_gate_state"))
    pb = PyBoy(str(ROM), window="null", cgb=True)
    m = pb.memory

    def tick(count):
        for _ in range(count):
            m[player + 15] = 200            # i-frames: nothing interrupts
            pb.tick()

    def place(x, y):
        for offset, value in ((9, x), (10, 0), (11, y), (12, 0)):
            m[player + offset] = value

    def clear_hostiles():
        for index in range(32):
            entity = entities + index * 28
            if m[entity] in (ENT_ENEMY, ENT_PROJECTILE):
                m[entity] = m[entity + 1] = 0

    def cooldown():
        return m[player + PL_FIRE_COOLDOWN]

    def notice():
        return tuple(m[0, WIN + 10 + i] for i in range(6))

    def press(button):
        pb.button(button)
        tick(4)

    def room():
        return m[run_state + RS_ROOM]

    tick(240)
    pb.button("start"); tick(30)
    pb.button("down"); tick(8)          # Sauran: A fires a shot
    pb.button("a"); tick(60)
    assert m[screen] == 5, "run did not start"

    # --- Riftwild arch into the stage-4 village (a stage transition).
    town_room = VILLAGE_ROOM[3]
    m[run_state + RS_ROOM] = STAGE_BOSS_ROOM[2]
    m[run_state + RS_BOSSES] = 3
    m[run_state + RS_WORLD_MODE] = 1
    m[run_state + RS_WORLD_SCREEN] = 34
    m[run_state + RS_WORLD_RETURN] = 0
    clear_hostiles()
    m[tilemap + 8 * 20 + 10] = 34
    place(72, 52)
    tick(60)
    assert m[run_state + RS_WORLD_MODE] == 1, "the Riftwild arch did not hold"
    assert m[gate] == ASKED and notice() == GATE_WORD, (
        f"the arch did not ask: state {m[gate]} notice {notice()}")
    press("a"); tick(60)
    assert m[run_state + RS_WORLD_MODE] == 1, "one A took the Riftwild arch"
    assert m[gate] == ARMED and notice() == AGAIN_WORD, (
        f"first A did not arm: state {m[gate]} notice {notice()}")
    press("a")
    for _ in range(240):
        tick(1)
        if room() == town_room and m[run_state + RS_WORLD_MODE] == 0:
            break
    assert room() == town_room, "A, A did not take the Riftwild arch"
    tick(120)

    # Control: away from the gate (and the residents), A does fire.
    clear_hostiles()
    residents = [(m[entities + i * 28 + 3], m[entities + i * 28 + 7])
                 for i in range(32) if m[entities + i * 28] == ENT_PICKUP]
    spot = next((x, y) for y in range(40, 112, 8) for x in range(16, 136, 8)
                if all(abs(x - rx) > 40 or abs(y - ry) > 40
                       for rx, ry in residents))
    place(*spot)
    tick(30)
    assert cooldown() == 0
    pb.button_press("a"); tick(3); pb.button_release("a")
    assert m[screen] == 5, f"control spot talked to a resident: {m[screen]}"
    assert cooldown() > 0, "control: A did not fire away from the gate"
    tick(60)

    # --- Village north gate into stage 4.
    clear_hostiles()
    seed = int.from_bytes(bytes(m[run_state + RS_SEED:run_state + RS_SEED + 4]),
                          "little")
    dungeon = dungeon_entry_room(3, seed)
    place(72, 0)
    tick(60)
    assert room() == town_room, "the village north gate did not hold"
    assert m[gate] == ASKED and notice() == GATE_WORD, (
        f"the village gate did not ask: state {m[gate]} notice {notice()}")
    assert cooldown() == 0
    pb.button_press("a"); tick(3)
    assert cooldown() == 0, "A at the gate fired the weapon"
    pb.button_release("a"); tick(60)
    assert room() == town_room, "a single A left the village"
    assert m[gate] == ARMED, f"first A did not arm: state {m[gate]}"

    # A then B: disarmed. One more A only re-arms; it does not leave.
    press("b"); tick(10)
    assert m[gate] == ASKED and notice() == GATE_WORD, (
        f"B did not disarm: state {m[gate]} notice {notice()}")
    press("a"); tick(60)
    assert room() == town_room, "A, B, A left the village"
    assert m[gate] == ARMED

    # Stepping off cancels; the question clears.
    place(72, 40)
    tick(10)
    assert m[gate] == 0, f"stepping off did not cancel: state {m[gate]}"
    assert notice() not in (GATE_WORD, AGAIN_WORD), (
        f"the question stayed up after stepping off: {notice()}")
    assert room() == town_room

    # Back at the gate it asks afresh; A, A goes.
    place(72, 0)
    tick(20)
    assert m[gate] == ASKED, f"the gate did not ask again: state {m[gate]}"
    press("a"); tick(10)
    assert room() == town_room
    press("a")
    for _ in range(240):
        tick(1)
        if room() == dungeon:
            break
    assert room() == dungeon, (
        f"A, A did not leave the village: room {room()}, expected {dungeon}")
    assert m[gate] == 0, f"the gate stayed set in the dungeon: {m[gate]}"
    pb.stop(save=False)
    print("[stage-gate] PASS Riftwild arch and village gate hold; one A "
          "stays, A then A goes, A then B disarms, stepping off cancels; "
          "no shot fired at the gate")


if __name__ == "__main__":
    main()
