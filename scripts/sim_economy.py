#!/usr/bin/env python3
"""Run-economy report for #275: stat cap rates and gold at stages 3, 6 and 9.

Builds on the explorer model in sim_stat_drop_curve.py (structured gifts,
boons, vault, per-kill drops, Riftwild) and adds what that oracle did not
report: DEF and LCK curves, how often each stat is AT its cap, and coins.

Gold model (Normal): every combat or Riftwild kill rolls pickup_roll_drop,
whose 1-coin band is COIN_BAND/256. Fixed coins are a small, documented
allowance per stage (boss purse and room caches). Two purses are shown:
"earned" (never spends) and "moderate" (buys the stage's stat item and a
heart, plus the two village upgrades), both clamped to COIN_CAP.

  python3 scripts/sim_economy.py            # before and after tables
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import List

import sim_stat_drop_curve as S

COIN_CAP = 999
FIXED_COINS_PER_STAGE = 30      # boss 5+5+5, cache and pot coins (allowance)
MODERATE_SPEND = (35, 35, 35 + 80, 35, 35, 35 + 80, 35, 35, 35)


@dataclass(frozen=True)
class Params:
    name: str
    atk_cap: int = 15
    def_cap: int = 10
    lck_cap: int = 10
    spd_cap: int = 12
    coin_band: int = 115          # of 256, Normal 1-coin drop per kill
    def_taper: bool = False       # Tough Skin / Ward Charm weights follow DEF
    def_mid: int = 2
    def_high: int = 4
    lck_mid: int = 99             # earned LCK where Lucky/Hunter drop to mid
    lck_high: int = 6
    boon_def_swap: bool = False   # a DEF boon past def_high becomes sustain
    lucky: int = 2                # Lucky Coin LCK
    hunter: int = 3               # Hunter's Eye LCK


BEFORE = Params("BEFORE (main)")
AFTER = Params("AFTER (#275 part 1)", atk_cap=20, lck_cap=20, coin_band=64,
               def_taper=True, def_mid=2, def_high=4, lck_mid=3, lck_high=6,
               boon_def_swap=True, lucky=1, hunter=2)
# What the hybrid DEF formula (part 2) would allow: the same, DEF cap 20.
AFTER_DEF20 = replace(AFTER, name="AFTER with DEF cap 20 (needs part 2)",
                      def_cap=20)


def weights(p: Params, atk, spd, dfn, lck, base_atk, base_spd, base_def):
    w = S.relic_weights(atk, spd, 0, base_atk, base_spd)   # ATK/SPD taper
    w[S.TOUGH - 10] = w[S.WARD - 10] = S.W_FULL
    lck_w = S.W_HIGH if lck >= p.lck_high else (S.W_MID if lck >= p.lck_mid else S.W_FULL)
    w[S.LUCKY - 10] = lck_w
    w[S.HUNTER - 10] = lck_w
    if p.def_taper:
        r = max(0, dfn - base_def)
        d = S.W_HIGH if r >= p.def_high else (S.W_MID if r >= p.def_mid else S.W_FULL)
        w[S.TOUGH - 10] = d
        w[S.WARD - 10] = min(d, lck_w)
    return w


def deltas(p: Params, idx: int):
    if idx == S.LUCKY:
        return (0, 0, 0, p.lucky)
    if idx == S.HUNTER:
        return (0, 0, 0, p.hunter)
    return S.DELTAS[idx]


def pick(p, rng, st):
    w = weights(p, st["atk"], st["spd"], st["def"], st["lck"],
                st["base_atk"], st["base_spd"], st["base_def"])
    total = sum(w)
    slot = (rng.randrange(256) * total) >> 8
    acc = 0
    for i, wi in enumerate(w):
        acc += wi
        if slot < acc:
            return 10 + i
    return 10


def apply(p, st, idx):
    da, ds, dd, dl = deltas(p, idx)
    st["atk"] = min(p.atk_cap, st["atk"] + da)
    st["spd"] = min(p.spd_cap, st["spd"] + ds)
    st["def"] = min(p.def_cap, st["def"] + dd)
    st["lck"] = min(p.lck_cap, st["lck"] + dl)


def run(p: Params, cid: int, seed: int):
    rng = random.Random(seed)
    pool = S.POOLS[cid]
    st = dict(atk=S.BASE_ATK[cid], spd=S.BASE_SPD[cid], lck=0,
              base_atk=S.BASE_ATK[cid], base_spd=S.BASE_SPD[cid],
              base_def=S.BASE_DEF[cid])
    st["def"] = st["base_def"]
    earned = moderate = 0
    out = []

    def drops(n):
        nonlocal earned, moderate
        for _ in range(int(round(n))):
            r = rng.randrange(256)
            if r < S.RELIC_BAND:
                apply(p, st, pick(p, rng, st))
            elif r < S.RELIC_BAND + p.coin_band:
                earned += 1
                moderate += 1

    for stage in range(9):
        apply(p, st, rng.choice(pool))          # shop item
        apply(p, st, rng.choice(pool))          # Farfold
        mean = S.expected_boons(stage)
        for _ in range(12):
            if rng.random() < mean / 12:
                b = S.BOON_POOL[rng.randrange(256) % 5]
                if p.boon_def_swap:
                    # A boon for a line already deep in its taper becomes
                    # sustain: Tough Skin -> Iron Heart, Lucky Coin and
                    # Ward Charm -> Mana Gem.
                    def_deep = st["def"] - st["base_def"] >= p.def_high
                    lck_deep = st["lck"] >= p.lck_high
                    if b == S.TOUGH and def_deep:
                        b = S.IRON
                    elif b == S.LUCKY and lck_deep:
                        b = S.MANA
                    elif b == S.WARD and (def_deep or lck_deep):
                        b = S.MANA
                apply(p, st, b)
        apply(p, st, pick(p, rng, st))          # secret vault
        drops(S.expected_combat_kills(stage))
        apply(p, st, rng.choice(pool))          # boss
        if stage in (2, 5):
            drops(S.expected_riftwild_kills(stage // 3))
            apply(p, st, pick(p, rng, st))
        else:
            drops(S.expected_riftwild_kills(stage // 3) // 3)
        earned = min(COIN_CAP, earned + FIXED_COINS_PER_STAGE)
        moderate = min(COIN_CAP, moderate + FIXED_COINS_PER_STAGE)
        moderate = max(0, moderate - MODERATE_SPEND[stage])
        out.append(dict(st, earned=earned, moderate=moderate))
    return out


def report(p: Params, n: int = 600) -> dict:
    print(f"\n## {p.name}: caps ATK {p.atk_cap} DEF {p.def_cap} SPD {p.spd_cap} "
          f"LCK {p.lck_cap}, coin band {p.coin_band}/256")
    print(f"{'hero':<8} {'stage':>5}  {'ATK':>11} {'DEF':>11} {'SPD':>11} "
          f"{'LCK':>11}   {'gold earned':>12} {'moderate':>9} {'at 999':>7}")
    caps = dict(atk=p.atk_cap, **{"def": p.def_cap}, spd=p.spd_cap, lck=p.lck_cap)
    table = {}
    for cid, name in enumerate(S.NAMES):
        runs = [run(p, cid, 8000 + i * 31 + cid) for i in range(n)]
        for stage in (3, 6, 9):
            snap = [r[stage - 1] for r in runs]
            cells = []
            for k in ("atk", "def", "spd", "lck"):
                mean = sum(s[k] for s in snap) / n
                at = 100 * sum(1 for s in snap if s[k] >= caps[k]) / n
                cells.append(f"{mean:4.1f} {at:3.0f}%cap")
                table[(name, stage, k)] = (mean, at)
            e = sorted(s["earned"] for s in snap)[n // 2]
            m = sorted(s["moderate"] for s in snap)[n // 2]
            full = 100 * sum(1 for s in snap if s["moderate"] >= COIN_CAP) / n
            table[(name, stage, "gold")] = (e, m, full)
            print(f"{name:<8} {stage:>5}  " + " ".join(f"{c:>11}" for c in cells)
                  + f"   {e:>12} {m:>9} {full:>6.0f}%")
    return table


def main() -> None:
    report(BEFORE)
    report(AFTER)
    report(AFTER_DEF20)


if __name__ == "__main__":
    main()
