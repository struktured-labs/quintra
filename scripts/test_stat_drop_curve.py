#!/usr/bin/env python3
"""Headless oracle + curve test for the ATK/SPD drop tune.

Asserts pickup_map_stat_relic identity at full weights, the taper bands
(read from src/game/stat_curve.h), class and boon tables, and that a
thorough Normal explorer run is not near max ATK by stage 2 and not yet
capped by stage 5. Since #1268 near-max arrives at stages 8-9; the whole
ATK/DEF/LCK curve is test_stat_curve.py's. Does not need a ROM.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim_stat_drop_curve import (
    ATK_CAP, BASE_ATK, BASE_SPD, BOON_POOL, NAMES, POOLS, SPD_CAP,
    boon_relic, map_stat_relic, relic_deltas, relic_weights, simulate_run,
    SPEED, POWER, TOUGH, WARD, SWIFT, LUCKY, HUNTER, BLOOD, IRON,
    W_FULL, W_MID, W_HIGH, ATK_MID, ATK_HIGH, SPD_ABS_HIGH, LCK_HIGH, DEF_MID, DEF_HIGH,
)


def test_full_weight_is_seed_identical():
    # Vespine at her starting line in a Boss Rush draft: every weight is 4,
    # total 40, the historical 10 + r % 10.
    atk, spd, lck = BASE_ATK[4], BASE_SPD[4], 0
    ba, bs = BASE_ATK[4], BASE_SPD[4]
    for r in range(256):
        got = map_stat_relic(r, atk, spd, lck, ba, bs, rush=True)
        assert got == 10 + (r % 10), (r, got)
    assert relic_weights(atk, spd, lck, ba, bs, rush=True) == [4] * 10
    # In a run the Iron Heart is never rolled (#1276): max HP is a secret.
    assert relic_weights(atk, spd, lck, ba, bs) == [0] + [4] * 9
    assert all(map_stat_relic(r, atk, spd, lck, ba, bs) != IRON
               for r in range(256))


def test_underflow_stays_full_weight():
    # A cursed or pacted read must never wrap unsigned and trip the taper.
    atk, spd, lck = 0, 0, 0
    w = relic_weights(atk, spd, lck, base_atk=4, base_spd=6, rush=True)
    assert w == [4] * 10
    assert map_stat_relic(11, atk, spd, lck, 4, 6, rush=True) == 10 + (11 % 10)


def test_high_taper_rules():
    # Vespine at the SPD high band: Speed is high, Swift is zeroed, Power
    # still full (earned ATK is 0).
    w = relic_weights(atk=4, spd=SPD_ABS_HIGH, lck=0, base_atk=4, base_spd=6)
    assert w[SPEED - 10] == W_HIGH
    assert w[SWIFT - 10] == 0
    assert w[POWER - 10] == W_FULL
    # Earned ATK at the mid band: Power and Blood at mid.
    w = relic_weights(atk=4 + ATK_MID, spd=6, lck=0, base_atk=4, base_spd=6)
    assert w[POWER - 10] == W_MID and w[BLOOD - 10] == W_MID
    # Earned ATK at the high band: Power and Blood high, Swift zeroed.
    w = relic_weights(atk=4 + ATK_HIGH, spd=6, lck=0, base_atk=4, base_spd=6)
    assert w[POWER - 10] == W_HIGH
    assert w[BLOOD - 10] == W_HIGH
    assert w[SWIFT - 10] == 0
    # The LCK high band tapers Lucky, Hunter and Ward, not Power.
    w = relic_weights(atk=4, spd=6, lck=LCK_HIGH, base_atk=4, base_spd=6)
    assert w[LUCKY - 10] == W_HIGH
    assert w[HUNTER - 10] == W_HIGH
    assert w[WARD - 10] == W_HIGH
    assert w[POWER - 10] == W_FULL
    # #1268: DEF tapers Tough Skin and Ward by its own bands.
    w = relic_weights(atk=4, spd=6, lck=0, base_atk=4, base_spd=6, defense=DEF_MID)
    assert w[TOUGH - 10] == W_MID and w[WARD - 10] == W_MID
    w = relic_weights(atk=4, spd=6, lck=0, base_atk=4, base_spd=6, defense=DEF_HIGH)
    assert w[TOUGH - 10] == W_HIGH and w[WARD - 10] == W_HIGH
    assert w[LUCKY - 10] == W_FULL


def test_tables():
    assert POOLS[0] == (12, 13, 16)
    assert POOLS[1] == (13, 16, 19)
    assert POOLS[2] == (12, 15, 13)
    assert POOLS[3] == (12, 15, 16)
    assert POOLS[4] == (12, 13, 15)
    # No class pool has more than one ATK or one SPD relic.
    for cid, pool in POOLS.items():
        atk = sum(1 for i in pool if relic_deltas(i)[0])
        spd = sum(1 for i in pool if relic_deltas(i)[1])
        assert atk <= 1 and spd <= 1, (NAMES[cid], pool, atk, spd)
        assert SWIFT not in pool
    # Boons: four sustain/utility entries, no stacking ATK/SPD, no Iron
    # Heart (#1276), full wrap.
    assert BOON_POOL == (13, 14, 15, 16)
    assert len(BOON_POOL) == 4
    for i in BOON_POOL:
        da, ds, _, _ = relic_deltas(i)
        assert da == 0 and ds == 0, i
    assert {boon_relic(r) for r in range(4)} == set(BOON_POOL)
    assert boon_relic(4) == BOON_POOL[0]
    assert boon_relic(5) == boon_relic(1)


def test_explorer_curve():
    n = 200
    # Per hero: list of (s2_atk_lo, s2_atk_hi, s2_spd_lo, s2_spd_hi,
    #                   s6_atk_lo, s2_near_atk_max_rate, s6_near_atk_min_rate)
    # Bounds are loose around the 400-run means from the oracle.
    for cid, name in enumerate(NAMES):
        s2_atk, s2_spd, s6_atk, s6_spd = [], [], [], []
        s2_near, s6_near = 0, 0
        for i in range(n):
            snaps = simulate_run(cid, seed=9000 + i * 17 + cid)
            s2_atk.append(snaps[2].atk)
            s2_spd.append(snaps[2].spd)
            s6_atk.append(snaps[6].atk)
            s6_spd.append(snaps[6].spd)
            if snaps[2].atk >= ATK_CAP - 2:
                s2_near += 1
            if snaps[6].atk >= ATK_CAP - 2:
                s6_near += 1
        m2a, m2s = sum(s2_atk) / n, sum(s2_spd) / n
        m6a, m6s = sum(s6_atk) / n, sum(s6_spd) / n
        r2, r6 = s2_near / n, s6_near / n
        # Early game is not stingy: at least some growth, but not near-max.
        assert m2a >= BASE_ATK[cid] + 1.5, (name, "s2 atk stingy", m2a)
        assert m2s >= BASE_SPD[cid], (name, "s2 spd stingy", m2s)
        assert r2 <= 0.10, (name, "near-max ATK by stage 2", r2, m2a)
        assert m2a <= ATK_CAP - 3, (name, "s2 atk too high", m2a)
        # #1268: near-max arrives at stages 8-9, not 6-7. This oracle counts
        # only kill drops, class relics and boons, so it holds just the
        # upper side: ATK still grows, and is not capped by stage 6.
        assert m6a > m2a, (name, "no growth after stage 2", m2a, m6a)
        assert m6a <= ATK_CAP - 1, (name, "ATK capped by stage 6", m6a, r6)
        # SPD must not be capped by stage 2 for anyone.
        assert sum(1 for v in s2_spd if v >= SPD_CAP - 2) / n <= 0.15, (
            name, "near-max SPD by stage 2", m2s)
        print(f"  {name:<10} S2 {m2a:.1f}/{m2s:.1f} (near ATK {100*r2:.0f}%)  "
              f"S6 {m6a:.1f}/{m6s:.1f} (near ATK {100*r6:.0f}%)")


def main():
    test_full_weight_is_seed_identical()
    test_underflow_stays_full_weight()
    test_high_taper_rules()
    test_tables()
    test_explorer_curve()
    print("[stat-drop-curve] PASS identity, tapers, tables, explorer curve")


if __name__ == "__main__":
    main()
