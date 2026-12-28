#!/usr/bin/env python3
"""Briar Crown reach for every hero (#1481), on the live ROM.

Before #1481 the shooters (Corvin, Picsean, Vespine) opened the crown a
third as often as Wolfkin and Sauran: every hero's primary carries its class
element, and only fire lit the hedge (43 of Wolfkin's 70 openings in six
average-tier fights were burns); pruning, the shooters' one route, needed a
shot across the trail, since one along it met the neighbouring hedge first.

With test_briar_crown's fixture (the hedge pinned so that trail segment k
sits on a known cell):

1. Ice, shadow and poison shots on live hedge each light a creep that runs
   to the crown and opens it for that element's own bloom (BLOOM_ICE,
   BLOOM_SHADOW, BLOOM_POISON, Normal ticks), with no burn status; the
   creep withers the hedge behind it, as a burn does.
2. A lightning shot creeps too since #1726, no burn. A fire shot burns: a short bloom
   (BLOOM_BURN) and the burn status on the crown.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_briar_reach.py
"""
import re
from pathlib import Path

from test_boss_identity import addr, enter_boss, put16, EN
from test_briar_crown import (BLOOM as BLOOM_ADDR, BURN_SEG, STATUS_KIND,
                              GROW, QSTATUS_BURN, TM, WITHER, cell_of, run)

LIVE = addr("_serpent_body_live")
ELEM_FIRE, ELEM_ICE, ELEM_LIGHTNING, ELEM_SHADOW, ELEM_POISON = 1, 2, 4, 8, 16
# briar_crown.c BLOOM_ICE / BLOOM_SHADOW / BLOOM_POISON, Normal ticks.
_SRC = (Path(__file__).resolve().parent.parent / "src/game/briar_crown.c").read_text()
BLOOM = {k: int(re.search(rf"#define BLOOM_{k.upper()}\s+(\d+)", _SRC).group(1))
         for k in ("ice", "lightning", "shadow", "poison")}


def shot_at(pb, px, py, element=0):
    """A stationary player shot whose hit point is pixel (px, py). It takes
    the HIGHEST free slot: entity_spawn searches from slot 0, and pb.tick can
    stop mid-frame after it chose the lowest one (#1433's flakes)."""
    for i in range(31, -1, -1):
        e = EN + i * 28
        if pb.memory[e] == 0:
            break
    else:
        raise AssertionError("no free entity slot")
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = 1                  # ENT_PROJECTILE
    put16(pb, e + 3, px - 3)          # hitbox 0x77: centre +3, +3
    put16(pb, e + 7, py - 3)
    pb.memory[e + 12] = 33
    pb.memory[e + 13] = 2
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 60
    pb.memory[e + 18] = element       # ai_data[1]: the shot's element bits
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 4
    pb.memory[e + 1] = 0x11           # EF_ACTIVE | EF_PLAYER_PROJ, last
    return e


def fire(pb, boss, cell, frames=6, element=0):
    e = shot_at(pb, cell[0] * 8 + 4, cell[1] * 8 + 4, element)
    run(pb, boss, frames)
    alive = pb.memory[e] == 1 and pb.memory[e + 1] & 0x01
    pb.memory[e] = pb.memory[e + 1] = 0
    return alive


def fresh(pb, boss):
    """Whole hedge, crown shut, no bud, no creep."""
    pb.memory[BLOOM_ADDR] = 0
    for _ in range(2400):
        if not pb.memory[GROW]:
            pb.memory[GROW] = 6           # meals: it regrows only by eating
        run(pb, boss, 1)
        if pb.memory[WITHER] == 0xFF and not pb.memory[BURN_SEG]:
            break
    assert pb.memory[WITHER] == 0xFF, f"the hedge never regrew ({pb.memory[WITHER]})"
    pb.memory[BLOOM_ADDR] = 0


def creep(pb, boss, element):
    """Light segment 20 with `element`; return (lit, bloom at arrival)."""
    fresh(pb, boss)
    run(pb, boss, 130)                # past any earlier creep's cooldown
    # The regrown hedge is painted over a few long frames: wait for the cell.
    tx, ty = cell_of(20)
    for _ in range(60):
        if pb.memory[LIVE + ty * 4 + (tx >> 3)] >> (tx & 7) & 1:
            break
        run(pb, boss, 1)
    else:
        raise AssertionError("segment 20 never came back")
    assert not fire(pb, boss, cell_of(20), element=element), "live hedge let a shot through"
    lit = pb.memory[BURN_SEG]
    if not lit:
        return 0, 0
    best = 0
    for _ in range(400):
        run(pb, boss, 1)
        best = max(best, pb.memory[BLOOM_ADDR])
        if not pb.memory[BURN_SEG]:
            break
    run(pb, boss, 1)
    best = max(best, pb.memory[BLOOM_ADDR])
    return lit, best


def main():
    pb, boss = enter_boss(1, keep_open=True)
    for i in range(20 * 17):
        if pb.memory[TM + i] not in (0, 3):
            pb.memory[TM + i] = 1
    pb.memory[boss + 14] = 200
    run(pb, boss, 20)
    j = (boss - EN) // 28

    # 1. Ice, shadow and poison each creep to their own bloom, no burn.
    for name, elem in (("ice", ELEM_ICE), ("lightning", ELEM_LIGHTNING), ("shadow", ELEM_SHADOW), ("poison", ELEM_POISON)):
        pb.memory[STATUS_KIND + j] = 0
        lit, bloom = creep(pb, boss, elem)
        assert lit in (19, 20), f"{name}: lit segment {lit}, not 20"
        assert BLOOM[name] - 2 <= bloom <= BLOOM[name], (
            f"{name}: the creep bloomed the crown for {bloom}, want {BLOOM[name]}")
        assert pb.memory[STATUS_KIND + j] != QSTATUS_BURN, f"{name}: the crown caught a burn"
        assert pb.memory[WITHER] == 20, f"{name}: withered from {pb.memory[WITHER]}"
        print(f"  ok  {name} creeps to the crown: bloom {bloom}, no burn, withered from 20")

    # 2. Fire still burns, short.
    lit, bloom = creep(pb, boss, ELEM_FIRE)
    # BLOOM_BURN, short beside the creeps' (65 since #1968, so a wreath can stand).
    burn = int(re.search(r"#define BLOOM_BURN\s+(\d+)", _SRC).group(1))
    assert lit in (19, 20) and burn - 15 < bloom <= burn and burn < min(BLOOM.values()), (
        f"fire: lit {lit}, bloom {bloom} (BLOOM_BURN {burn})")
    assert pb.memory[STATUS_KIND + j] == QSTATUS_BURN, "fire: the crown caught no burn"
    print(f"  ok  fire burns (bloom {bloom}, burn status)")
    pb.stop(save=False)
    print("[briar-reach] PASS")


if __name__ == "__main__":
    main()
