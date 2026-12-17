#!/usr/bin/env python3
"""Live-ROM contract (#207): champions start low and grow by heart containers.

  * New Game on Normal, through the real title and class select, starts each
    hero at full health with the #207 maximum: Wolfkin/Picsean/Vespine 8
    (Vespine 6 until #710), Sauran 10, Corvin (glass cannon, #214) 6
    half-hearts (all even: no trailing half container).
  * A heart container (an Iron Heart item pickup) adds 2 max HP and 2 HP
    below the cap. Since #1276 they come from secrets, not a Colossus, so
    the test turns the Colossus's relic pickup into one; the sources are
    test_heart_sources.py's contract.
  * At the 16 half-heart cap the same container mends 2 HP instead.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from test_boss_identity import EN, PL, ROM, addr, enter_boss  # noqa: E402
from quintra_harkstone import keep_open  # noqa: E402
from test_boss_rewards import setup_projectile  # noqa: E402

SCREEN = addr("_loop_current_screen")
TITLE, CLASS_SELECT, ROOM = 1, 2, 5
ENTITY_SIZE = 28
ENT_PICKUP, PICKUP_ITEM, IRON_HEART = 3, 3, 10
HP_CAP = 16
EXPECT = {0: 8, 1: 10, 2: 6, 3: 8, 4: 8}   # Corvin 6: glass cannon (#214)
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def tick(pb, n=1):
    for _ in range(n):
        pb.tick()


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def tap(pb, button):
    pb.button_press(button)
    tick(pb, 4)
    pb.button_release(button)
    tick(pb, 6)


def starting_health(cls):
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    try:
        assert until(pb, lambda: pb.memory[SCREEN] == TITLE, 3000), "no title"
        tick(pb, 30)
        tap(pb, "start")
        assert until(pb, lambda: pb.memory[SCREEN] == CLASS_SELECT, 300), "no class select"
        tick(pb, 20)
        for _ in range(cls):
            tap(pb, "down")
        tap(pb, "a")
        assert until(pb, lambda: pb.memory[SCREEN] == ROOM, 1500), "no room"
        tick(pb, 30)
        assert pb.memory[PL] == cls, f"class {pb.memory[PL]} != {cls}"
        return pb.memory[PL + 1], pb.memory[PL + 2]
    finally:
        pb.stop(save=False)


def items_near_boss(pb):
    out = []
    for i in range(32):
        a = EN + i * ENTITY_SIZE
        if (pb.memory[a] == ENT_PICKUP and pb.memory[a + 1] & 1
                and pb.memory[a + 17] == PICKUP_ITEM):
            out.append((a, pb.memory[a + 18], pb.memory[a + 3], pb.memory[a + 7]))
    return out


def kill_colossus():
    pb, boss = enter_boss(0, keep_open=True)
    keep_open(pb, 0)                      # Harkstone's core (#1445)
    pb.memory[boss + 14] = 1
    shot = next(EN + k * ENTITY_SIZE for k in range(32) if EN + k * ENTITY_SIZE != boss)
    setup_projectile(pb, shot, pb.memory[boss + 3], pb.memory[boss + 7], player_owned=True)
    pb.memory[PL + 9] = 144
    pb.memory[PL + 11] = 112
    tick(pb, 20)
    return pb


def collect_heart(pb, hp_max, hp):
    items = items_near_boss(pb)
    assert len(items) == 1 and items[0][1] != IRON_HEART, (
        f"#1276: a Colossus leaves its relic only: {items}")
    a, _, x, y = items[0]
    pb.memory[a + 18] = IRON_HEART       # a secret's heart container
    pb.memory[PL + 1] = hp_max
    pb.memory[PL + 2] = hp
    for _ in range(30):
        pb.memory[PL + 9] = max(0, x - 4)
        pb.memory[PL + 11] = max(0, y - 6)
        pb.tick()
        if not pb.memory[a + 1] & 1:
            break
    tick(pb, 4)
    assert not pb.memory[a + 1] & 1, "the champion could not collect the heart container"
    return pb.memory[PL + 1], pb.memory[PL + 2]


def main():
    starts = {}
    for cls, want in EXPECT.items():
        hp_max, hp = starting_health(cls)
        assert hp_max == want and hp == want, (
            f"{NAMES[cls]} starts at {hp}/{hp_max}, expected {want}/{want}")
        assert hp_max % 2 == 0, f"{NAMES[cls]} starts on a half container"
        starts[NAMES[cls]] = hp_max

    pb = kill_colossus()
    try:
        got = collect_heart(pb, 8, 5)
        assert got == (10, 7), f"heart container below the cap gave {got}, expected (10, 7)"
    finally:
        pb.stop(save=False)

    pb = kill_colossus()
    try:
        got = collect_heart(pb, HP_CAP, 10)
        assert got == (HP_CAP, 12), f"heart container at the cap gave {got}, expected (16, 12)"
    finally:
        pb.stop(save=False)

    print(f"[starting-hearts] PASS starts {starts}; a heart container "
          f"adds 2 max HP (8->10) and mends 2 at the cap")


if __name__ == "__main__":
    main()
