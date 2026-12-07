#!/usr/bin/env python3
"""ROM contract: a Chart queued before a village survives it (#333).

Stages 4 and 7 are entered through a village. The Riftwild gate into the
village used to run the whole dungeon-begin transaction, moving the queued
Chart into the village's dungeon_seen; the village north gate then copied
the now-empty queue over it, so the Chart never reached its dungeon.

Seed a full Wild Chart queue, take the real post-stage-3 gate into the
village, check the queue is still queued there, then take the north gate
and require the whole dungeon revealed with the Chart flag set.
"""

import re
from pathlib import Path

from pyboy import PyBoy
from quintra_topology import STAGE_BOSS_ROOM, VILLAGE_ROOM, dungeon_entry_room

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

# run_state offsets (src/game/run_state.h).
RS_ROOM, RS_BOSSES, RS_WORLD_MODE, RS_WORLD_SCREEN, RS_WORLD_RETURN = 1, 11, 17, 18, 19
RS_SEEN = (20, 29, 31, 33)
RS_QUEUE = (25, 30, 32, 34)
RS_CHART_FLAGS = 93
FULL_CHART = (0xFF, 0xFF, 0xFF, 0x3F)   # a Wild/village Chart: every cell


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def main():
    run_state, player, entities, screen, tilemap = map(addr, (
        "_run_state", "_player", "_entities", "_loop_current_screen",
        "_room_tilemap"))
    pb = PyBoy(str(ROM), window="null", cgb=True)
    m = pb.memory

    def tick(count):
        for _ in range(count):
            pb.tick()

    def place(x, y):
        for offset, value in ((9, x), (10, 0), (11, y), (12, 0)):
            m[player + offset] = value

    def clear_hostiles():
        for index in range(32):
            entity = entities + index * 28
            if m[entity] == 2:
                m[entity] = m[entity + 1] = 0

    def queue():
        return tuple(m[run_state + o] for o in RS_QUEUE)

    def seen():
        return tuple(m[run_state + o] for o in RS_SEEN)

    tick(240)
    pb.button("start"); tick(30)
    pb.button("a"); tick(60)
    assert m[screen] == 5, "run did not start"

    # The real post-boss Riftwild arch into the stage-4 village (the same
    # transaction test_cartographer_scout.py drives), with a full Chart
    # already queued, as a Wild Chart won in the Riftwild leaves it.
    town_room = VILLAGE_ROOM[3]
    m[run_state + RS_ROOM] = STAGE_BOSS_ROOM[2]
    m[run_state + RS_BOSSES] = 3
    m[run_state + RS_WORLD_MODE] = 1
    m[run_state + RS_WORLD_SCREEN] = 34
    m[run_state + RS_WORLD_RETURN] = 0
    for o, v in zip(RS_QUEUE, FULL_CHART):
        m[run_state + o] = v
    clear_hostiles()
    m[tilemap + 8 * 20 + 10] = 34
    place(72, 52)
    for _ in range(240):
        tick(1)
        if m[run_state + RS_ROOM] == town_room and m[run_state + RS_WORLD_MODE] == 0:
            break
    assert m[run_state + RS_ROOM] == town_room, "did not reach the village"
    tick(120)   # the banked village build lags the room counter
    assert queue() == FULL_CHART, (
        f"village door consumed the queued Chart: queue {queue()}")

    # North gate: the Chart lands on the dungeon beyond the village.
    clear_hostiles()
    seed = int.from_bytes(bytes(m[run_state + 2:run_state + 6]), "little")
    expected = dungeon_entry_room(3, seed)
    place(72, 0)
    for _ in range(240):
        tick(1)
        if m[run_state + RS_ROOM] == expected:
            break
    assert m[run_state + RS_ROOM] == expected, (
        f"north gate entered room {m[run_state + RS_ROOM]}, expected {expected}")
    tick(10)
    assert seen() == FULL_CHART, f"Chart lost at the village: seen {seen()}"
    assert m[run_state + RS_CHART_FLAGS] & 1, "Chart flag not set in the dungeon"
    assert queue() == (0, 0, 0, 0), f"Chart leaked past its dungeon: {queue()}"
    pb.stop(save=False)
    print("[village-chart] PASS a queued Chart survives the village and "
          "reveals the dungeon beyond it")


if __name__ == "__main__":
    main()
