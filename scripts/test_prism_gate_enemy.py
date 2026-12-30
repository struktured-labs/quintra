#!/usr/bin/env python3
"""A Prism gate cannot close around a Fold Star (#1838).

The stage-9 room 192 sweep saw a star at (80,112) go from cracked floor
to solid pillar without moving. Exercise a real orb hit and timer reset,
with the burrows muted and the star held still until the gate rises.
"""
import test_prism_toggle as tp
from test_wolfkin_max_dive_spin import crawler
from test_prism_toggle import (
    CLASS, EN, FLIPS, PL, RAISED, addr, generated_room, put16, tile,
)


def fixtures(pb, kind):
    for i in range(12 * 11):
        cls = pb.memory[CLASS + i]
        if cls & 3 == kind:
            yield (cls >> 2) & 7, 3 + 2 * (i % 12), 4 + 2 * (i // 12)


def plant(pb, slot, x, y):
    assert not pb.memory[EN + 28 * slot + 1] & tp.EF_ACTIVE
    # Use the stationary enemy fixture (STOP), with the Fold Star's kind
    # and small body. It cannot escape by walking before the timer resets.
    ep = crawler(pb, slot, x * 8, y * 8, hp=50)
    pb.memory[ep + 17] = 11  # Fold Star
    pb.memory[ep + 25] = 0x66


def probe(pb, _tiles):
    pb.tick(60)
    assert pb.memory[tp.KIND] == tp.PUZZLE_PRISM_TOGGLE
    tp.quiet(pb)
    mask = pb.memory[RAISED]
    gates = list(fixtures(pb, tp.KIND_GATE))
    for n, x, y in fixtures(pb, tp.KIND_ORB):
        flips = pb.memory[FLIPS + n]
        if flips & mask and flips & ~mask:
            break
    else:
        raise AssertionError("need a coupled switch")
    put16(pb, PL + 9, 8)
    put16(pb, PL + 11, 8)
    pb.memory[PL + 15] = 180
    for expired in (False, True):
        old = pb.memory[RAISED]
        _, gx, gy = next(g for g in gates if (flips & ~old) >> g[0] & 1)
        assert tile(pb, gx, gy) == tp.FLOOR2
        slot = 25  # the archived Vespine run, above bit 15
        plant(pb, slot, gx, gy)
        plant(pb, 24, 10, 2)  # clear outer ring
        if expired:
            pb.memory[addr('_prism_seconds')] = 1
        else:
            tp.plant_shot(pb, x, y)
        for _ in range(180):
            pb.tick()
            if pb.memory[RAISED] != old and tile(pb, gx, gy) == tp.PILLAR:
                break
        else:
            raise AssertionError(("gate never rose", gx, gy, expired))
        pb.tick(3)
        ep, px, py = next((ep, px, py) for i, ep, px, py in tp.iter_enemies(pb)
                          if i == slot)
        assert pb.memory[ep + 17] == 11
        assert any(i == 24 and (x, y) == (80, 16)
                   for i, _, x, y in tp.iter_enemies(pb)), "outer guard moved"
        assert all(tile(pb, (px + dx) // 8, (py + dy) // 8)
                   in (tp.FLOOR, tp.FLOOR2) for dx in (1, 6) for dy in (1, 6)), (
            "Fold Star inside gate", gx, gy, px, py, expired)
        tp.quiet(pb)
    assert pb.memory[RAISED] == mask


if __name__ == "__main__":
    seed, _, cell = tp.find_case(8)
    generated_room(8, seed, local_room=cell, probe=probe)
    print("[prism-gate-enemy] PASS switch and timer both release the Fold Star")
