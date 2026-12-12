#!/usr/bin/env python3
"""QA: solve Shadow Keep's Turret Churn (#997) as each of the five heroes.

Real d-pad and A presses only: no shield, no memory pokes after the room is
built. Two routes per hero, each from a fresh room:
  time    wait in the wing beside the side door, step through while it
          stands open, walk to the prize plate.
  silence stand in the turret's south lane and fire the A primary north
          until the turret dies (4 hits), then walk in through the open
          door.
Prints frames, HP lost and the outcome per hero and route. The script does
not fail: it is a QA probe.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_stage_states  # noqa: E402
import test_stage_archetypes as tsa  # noqa: E402
import test_churn_room as t  # noqa: E402

HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
SEED = int(os.environ.get("CHURN_SEED", "0xCAFE1234"), 16)
LIMIT = 4000


def with_hero(class_id):
    orig = make_stage_states.boot_to_stage

    def boot(rom, addrs, stage, difficulty, _cls):
        return orig(rom, addrs, stage, difficulty, class_id)
    tsa.boot_to_stage = boot


def solved(r):
    return bool(r.m(t.PUZZLES) & t.SOLVED_BIT)


def into_wing(r):
    """From the entrance apron: east along the hall, north into the wing."""
    r.set_pos(*t.at(-2, 10))
    r.tick(2)
    r.walk(7, 10)
    r.walk(7, 4, axis_first="y")


def route_time(r):
    f0, hp0 = r._f, r.hp()
    into_wing(r)
    r.walk(6, 4)
    while r._f - f0 < LIMIT and not solved(r):
        if r.m(t.CDOOR) and r.m(t.CLOCK) > 24:
            r.walk(3, 4, limit=60)
            r.walk(3, 2, axis_first="y", limit=60)
        else:
            r.tick(1)
    return r._f - f0, hp0 - r.hp()


def route_silence(r):
    f0, hp0 = r._f, r.hp()
    into_wing(r)
    r.walk(10, 5)
    r.walk(10, 4, axis_first="y")
    r.press("up", held=2, rel=2)          # face north
    shots = 0
    while r._f - f0 < LIMIT and r.m(t.CHP):
        r.press("a", held=3, rel=9)
        shots += 1
    killed = r.m(t.CHP) == 0
    if killed:
        r.walk(6, 4)
        r.walk(3, 4, limit=120)
        r.walk(3, 2, axis_first="y", limit=120)
    return r._f - f0, hp0 - r.hp(), shots, killed


def main():
    rows = []
    for cid, hero in enumerate(HEROES):
        with_hero(cid)
        r, cell = t.open_room(SEED)
        cls = r.m(t.PL + 0)
        f, hurt = route_time(r)
        rows.append((hero, "time", solved(r), f, hurt, "", cell, cls))
        r.pb.stop(save=False)
        r, cell = t.open_room(SEED)
        f, hurt, shots, killed = route_silence(r)
        rows.append((hero, "silence", solved(r), f, hurt,
                     f"{shots} presses, turret {'dead' if killed else 'alive hp ' + str(r.m(t.CHP))}",
                     cell, cls))
        r.pb.stop(save=False)
        print(*rows[-2], sep=" | ", flush=True)
        print(*rows[-1], sep=" | ", flush=True)
    print("[qa-churn] hero | route | solved | frames | hp lost | note | cell | player[0]")
    for row in rows:
        print("  " + " | ".join(str(x) for x in row))


if __name__ == "__main__":
    main()
