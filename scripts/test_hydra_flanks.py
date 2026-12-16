#!/usr/bin/env python3
"""The huge Hydra's heads reach a hero beside the coil's upper flanks (#1367).

After #1359 made the coil a body, lane6's stage-8 sweep found the pilot
parked just outside it, by its upper corners: (50, 25) and (158, 31). The
heads rest below the coil (y 60-76) and strike only down from their rests,
so a hero beside the coil and above every rest was out of every strike,
while the coil caught their shots. For 5,400 frames nobody lost a point.

Beside the coil a head now strikes up as well, as high as the coil's top.
For each spot in that band this pins the hero (hostile shots cleared, the
Hydra's HP held so no act changes) and lets the heads take their turns. A
strike counts when a lunging or biting head's box (hydra_huge_contact's
own test) lands on the hero, and the hero must lose HP.
A control under the coil's foot shows the downward strikes unchanged.
"""
import os

from test_boss_identity import PL, enter_boss, put16
from test_huge_golem import clear_hostile_shots, ent16
from test_huge_hydra import COIL, head, states

PLAYER_HP, IFRAMES = PL + 2, PL + 15
LUNGE, BITE = 2, 3
CLOCK = int(os.environ.get("QUINTRA_COIL_CLOCK", 181))
FOOT = COIL[1] + COIL[3]
# Beside the coil (x 64..160 at full width), above the heads' rests.
SPOTS = [(50, 25), (158, 31), (44, 12), (166, 16), (40, 40)]
FRAMES = 900


def landed(pb, x, y):
    for i in range(3):
        hx, hy, s, _ = head(pb, i)
        if s in (LUNGE, BITE) and x + 13 > hx + 2 and x + 3 < hx + 14 \
                and y + 15 > hy + 4 and y + 9 < hy + 14:
            return i
    return None


def probe(pb, boss, hp_b, x, y):
    """(strikes that landed, HP lost) pinned at (x, y) for FRAMES frames."""
    strikes, lost, was = 0, 0, None
    for _ in range(FRAMES):
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        clear_hostile_shots(pb)
        pb.memory[boss + 14] = hp_b
        hp = pb.memory[PLAYER_HP] = pb.memory[PL + 1]
        pb.tick()
        lost += hp - pb.memory[PLAYER_HP]
        now = landed(pb, x, y)
        if now is not None and was is None:
            strikes += 1
        was = now
    return strikes, lost


def main():
    pb, boss = enter_boss(7, keep_open=True, clock=CLOCK)
    assert pb.memory[boss + 19] == 7, "not the Hydra"
    hp_b = pb.memory[boss + 14]
    fails = []
    for x, y in SPOTS + [(COIL[0] + COIL[2] // 2 - 8, FOOT + 8)]:
        strikes, lost = probe(pb, boss, hp_b, x, y)
        print(f"  ({x:3},{y:3}): {strikes} strike(s) landed, {lost} HP lost "
              f"(heads {states(pb)}, hero now {ent16(pb, PL, 9)},{ent16(pb, PL, 11)})")
        if strikes == 0 or lost == 0:
            fails.append((x, y, strikes, lost))
    pb.stop(save=False)
    assert not fails, f"no head reached the hero at (x, y, strikes, HP lost) {fails}"
    print("PASS: test_hydra_flanks")


if __name__ == "__main__":
    main()
