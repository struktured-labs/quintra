#!/usr/bin/env python3
"""Live-ROM contract (#569): regular monsters never show a health bar.

Playtest: a regular monster showed the boss bar. It was Corvin's raven
sight, which put the first regular enemy of every Corvin run on the
(mini)boss overlay. Only (mini)bosses get a bar now (test_boss_bar.py).
For every class, a regular-room Skeleton that is hit (HP below its max) and
then hit again draws no bar cell.
"""

import re
from pathlib import Path

from pyboy import PyBoy

from test_boss_bar import bar_cells


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SCREEN_ROOM = 5


def addr(name: str) -> int:
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def corvin_skeleton_room(class_down: int = 2):
    """Enter a room as class `class_down` (cursor steps from Wolfkin) and
    replace its bodies with one regular-room Skeleton at 9 of 13 HP."""
    run_state, player, entities, screen = map(addr, (
        "_run_state", "_player", "_entities", "_loop_current_screen"))
    pb = PyBoy(str(ROM), window="null", cgb=True)

    def tick(count: int) -> None:
        for _ in range(count):
            pb.tick()

    tick(240)
    pb.button("start"); tick(30)
    for _ in range(class_down):
        pb.button("down"); tick(8)
    pb.button("a"); tick(90)
    assert pb.memory[screen] == SCREEN_ROOM and pb.memory[player] == class_down, \
        "could not enter a room as the requested class"

    # Create the exact regular-room Skeleton model without invoking any debug
    # combat shortcut. Its base HP is 10; at four cleared bosses procgen adds
    # 1 + floor(4/2), so 9 HP is three quarters of its genuine 13 HP maximum.
    for i in range(32 * 28):
        pb.memory[entities + i] = 0
    pb.memory[run_state + 1] = 25     # local dungeon room 1: ordinary combat
    pb.memory[run_state + 11] = 4     # stage-scaling source of truth
    enemy = entities
    pb.memory[enemy] = 2              # ENT_ENEMY
    pb.memory[enemy + 1] = 7          # ACTIVE | ALIVE | ON_SCREEN
    pb.memory[enemy + 3] = 120        # x integer byte in fix8_t
    pb.memory[enemy + 7] = 96         # y integer byte in fix8_t
    pb.memory[enemy + 14] = 9
    pb.memory[enemy + 17] = 3         # ENEMY_SKELETON
    return pb, enemy


def main() -> None:
    for cls, name in enumerate(("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")):
        pb, enemy = corvin_skeleton_room(class_down=cls)
        for hp in (9, 5):            # two hits off a 13-HP Skeleton
            pb.memory[enemy + 14] = hp
            for _ in range(6):
                pb.tick()
                cells = bar_cells(pb)
                assert not cells, f"{name}: a regular monster at {hp} HP shows a bar {cells}"
        assert pb.memory[enemy] == 2 and pb.memory[enemy + 1] & 1, \
            f"{name}: the Skeleton died; the no-bar check would be vacuous"
        pb.stop(save=False)
    print("[regular-no-bar] PASS no class shows a bar on a hit regular monster")


if __name__ == "__main__":
    main()
