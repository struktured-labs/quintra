#!/usr/bin/env python3
"""The three witnesses' words lead to the rift, and nowhere else (#1926).

A detective who knows only what a player knows: the dungeon's map. In a dungeon
with a rift it goes to its three witnesses, reads both pages off the screen, and
strikes out every room a hint does not fit, on the Python map of the dungeons
(quintra_topology.py), which shares no code with the plan. What is left must be
one room, the rift's, and two hints alone must not be enough everywhere. A used
rift is not spoken of, and with rifts off the witnesses say what they always did.

    uv run --with pyboy python scripts/test_warp_words.py
"""
import os

from quintra_topology import (
    dungeon_cell_xy, dungeon_distances_from, dungeon_entry_cell, dungeon_maze_neighbor, dungeon_size, mission_graph,
)
from test_dialogue import PICKUP_WAYFARER, SCREEN_DIALOG, clear_hostiles, pickups, put16
from test_stage_archetypes import PL
from test_warp_rift import SCREEN, enter, reference, run, shot, tap

SEEDS = tuple(int(s, 16) for s in os.environ.get(
    "QUINTRA_RIFT_SEEDS", "CAFE1234,51A70031,1A2B3C4D,73CF256D,00C0FFEE,9E3779B1").split(","))
FONT = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
WITNESSES = (5, 11, 17)
KINDS = set()


def page(pb):
    text = []
    for y in (5, 7, 9):
        row = bytes(pb.memory[0, 0x9800 + y * 32 + x] for x in range(20))
        text.append("".join(FONT[t] if t < len(FONT) else "?" for t in row).strip())
    return text


def talk(pb):
    """Both pages of the room's witness."""
    m = pb.memory
    run(pb, 90)
    clear_hostiles(pb)
    who = pickups(pb, PICKUP_WAYFARER)
    assert len(who) == 1, f"{len(who)} witnesses"
    x, y = (m[who[0] + k] | m[who[0] + k + 1] << 8 for k in (3, 7))
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, max(0, y - 20))
    run(pb, 40)
    tap(pb, "a", 30)
    assert m[SCREEN] == SCREEN_DIALOG, "no talk"
    one = page(pb)
    tap(pb, "a", 30)
    return one, page(pb)


def fits(words, seed, stage):
    """The rooms a player's reading of the hint leaves."""
    size = dungeon_size(stage)
    entry = dungeon_entry_cell(size, seed, stage)
    dist = dungeon_distances_from(size, seed, stage, entry)
    graph = mission_graph(size, seed, stage)
    wardens = {graph["warden"], graph["deep_warden"]}
    people = {c for c in (5, 11, 17, 23) if c < size - 3}
    doors = {c: [dungeon_maze_neighbor(c, size, d, seed, stage) for d in range(4)] for c in range(size)}
    hint = " ".join(words[1:])
    counts = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4}
    col = lambda c: dungeon_cell_xy(c)[0]
    row = lambda c: dungeon_cell_xy(c)[1]
    beside = lambda c, who: any(n in who for n in doors[c])
    rules = {
        "ON YOUR MAP IT IS HIGH UP": lambda c: row(c) < 2,
        "ON YOUR MAP IT IS HALFWAY DOWN": lambda c: row(c) == 2,
        "ON YOUR MAP IT IS FAR DOWN": lambda c: row(c) > 2,
        "ON YOUR MAP IT IS IN THE EAST HALF": lambda c: col(c) >= 3,
        "ON YOUR MAP IT IS IN THE WEST HALF": lambda c: col(c) < 3,
        "ON YOUR MAP IT IS AT A SIDE EDGE": lambda c: col(c) in (0, 5),
        "ON YOUR MAP IT IS NOT AT A SIDE EDGE": lambda c: col(c) not in (0, 5),
        "A WARDEN WAITS ONE DOOR FROM IT": lambda c: beside(c, wardens),
        "NO WARDEN WAITS ONE DOOR FROM IT": lambda c: not beside(c, wardens),
        "ONE OF US LIVES ONE DOOR FROM IT": lambda c: beside(c, people),
        "NONE OF US LIVES ONE DOOR FROM IT": lambda c: not beside(c, people),
        "EIGHT ROOMS OR MORE FROM THE ENTRANCE": lambda c: dist[c] >= 8,
        "UNDER EIGHT ROOMS FROM THE ENTRANCE": lambda c: dist[c] < 8,
        "ITS ROOM HAS A DOOR NORTH": lambda c: doors[c][0] is not None,
        "ITS ROOM HAS NO DOOR NORTH": lambda c: doors[c][0] is None,
        "ITS ROOM HAS A DOOR SOUTH": lambda c: doors[c][2] is not None,
        "ITS ROOM HAS NO DOOR SOUTH": lambda c: doors[c][2] is None,
    }
    for name, n in counts.items():
        rules[f"ITS ROOM HAS {name} DOOR{'S' if n > 1 else ''}"] = (
            lambda c, n=n: sum(x is not None for x in doors[c]) == n)
    assert hint in rules, f"no player can read this: {words}"
    KINDS.add(hint)
    return {c for c in range(size) if rules[hint](c) and c != entry}


def main():
    cases = two = 0
    for seed in SEEDS:
        for stage, way in sorted(reference(seed).items()):
            what = f"{seed:08X}, stage {stage + 1}"
            left = []
            for cell in WITNESSES:
                pb = enter(stage, seed, cell)
                one, hint = talk(pb)
                shot(pb, f"words-{seed:08X}-{stage}-{cell}")
                pb.stop(save=False)
                assert one == ["A RIFT SLEEPS HERE", "READ YOUR MAP WHERE", "THE FLOOR TURNS"], f"{what}: {one}"
                assert hint[0] == "OF THE RIFT I KNOW", f"{what}: {hint}"
                left.append(fits(hint, seed, stage))
            assert left[0] & left[1] & left[2] == {way[0]}, f"{what}: leaves {left[0] & left[1] & left[2]}, it is {way[0]}"
            two += any(len(a & b) > 1 for a, b in ((left[0], left[1]), (left[0], left[2]), (left[1], left[2])))
            cases += 1
    for on, used in ((1, 0x0C), (0, 0)):
        pb = enter(stage, seed, WITNESSES[0], on=on, used=used)
        if not on:
            def off(p, n, **kw):
                for _ in range(n):
                    p.memory[PL + 15] = 60
                    p.tick()
            globals()["run"] = off
            import test_warp_rift
            test_warp_rift.run = off
        one, hint = talk(pb)
        pb.stop(save=False)
        assert "RIFT" not in " ".join(one + hint), f"rifts {on}, used {used}: {one} {hint}"
    assert two, "two witnesses are always enough"
    print(f"[warp-words] PASS {cases} dungeons: three witnesses leave one room, the rift's; {len(KINDS)} different "
          f"hints read; a used rift and rifts off: the old words")


if __name__ == "__main__":
    main()
