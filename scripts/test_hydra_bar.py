#!/usr/bin/env python3
"""Live-ROM contract for the Blood Hydra's boss bar v2 (#1584).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - Bloodtide (the Doom Strike), once in Acts II and III and twice in Act
    IV: every head draws back and holds, three dry islands along the south
    keep the calm (crystal) palette for HB_DOOM_OMEN ticks; on an island the
    hero is spared, in the open they drop to one heart;
  - every floor cell outside the coil reaches an island within 3/4 of the
    omen at the slowest hero's pace;
  - tearing a tenth of its health away during the omen breaks the tide;
  - Blood Rain pools (boss_floor BF_LAVA) from Act II, wall vents (BF_WALL)
    in Act IV;
  - Hydralings (Bog Toads) sprout from the stump of the head Act II
    withers, two at most.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_hydra_bar.py
"""
import re
from pathlib import Path

from test_unnamer_bar import (ACT, BF_KIND, DOOM, HP, IFRAMES, attr, calm,
                              hero_at_tile)
from test_boss_identity import EN, PL, addr, enter_boss

ROOT = Path(__file__).resolve().parent.parent
BAR_H = (ROOT / "src/game/hydra_bar.h").read_text()
BAR_C = (ROOT / "src/game/hydra_bar.c").read_text()
SHOTS = ROOT / "tmp"


def const(name):
    return int(re.search(rf"#define {name} +(\d+)", BAR_H).group(1))


OMEN, ISL, ISL_Y = const("HB_DOOM_OMEN"), const("HB_ISLAND"), const("HB_ISLAND_Y")
ISL_X = [int(v) for v in re.search(r"isl_x\[HB_ISLANDS\] = \{([^}]*)\}", BAR_C).group(1).split(",")]
FORCE = addr("_hb_force")
BOG_TOAD = 26
BF_LAVA, BF_WALL = 1, 5
CRYSTAL_PAL = 2
COIL = (8, 1, 12, 5)                    # hydra_huge.h HH_X0, HH_Y0, HH_W, HH_H
SLOWEST_PX_PER_FRAME = 0.8


def reachability():
    cells = [(x + i, ISL_Y + j) for x in ISL_X for i in range(ISL) for j in range(ISL)]
    worst = 0
    cx, cy, cw, ch = COIL
    for ty in range(1, 16):
        for tx in range(1, 27):
            if cx <= tx < cx + cw and cy <= ty < cy + ch:
                continue
            worst = max(worst, min(abs(tx - a) + abs(ty - b) for a, b in cells) * 8)
    budget = OMEN * SLOWEST_PX_PER_FRAME
    assert worst <= budget * 0.75, f"an island is {worst} px away, past 3/4 of {budget:.0f} px"
    return worst


def run(pb, boss, frames, hp=None, hero=(14, 14)):
    for _ in range(frames):
        pb.memory[HP] = max(pb.memory[HP], 8)
        pb.memory[IFRAMES] = 60
        if hp is not None:
            pb.memory[boss + 14] = hp
        if hero:
            hero_at_tile(pb, *hero)
        calm(pb, boss)
        pb.tick()


def toads(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 17] == BOG_TOAD)


def tide(pb, boss, hp):
    pb.memory[FORCE] = 1
    for _ in range(60):
        run(pb, boss, 1, hp)
        if pb.memory[DOOM] == 1:
            break
    assert pb.memory[DOOM] == 1, f"no Bloodtide (doom {pb.memory[DOOM]})"
    run(pb, boss, 8, hp)


def run_omen(pb, boss, hp, where, start_hp=10):
    for n in range(400):
        hero_at_tile(pb, *where)
        pb.memory[IFRAMES] = 0
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = start_hp
        pb.memory[boss + 14] = hp
        calm(pb, boss)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return n + 1, pb.memory[HP]
    raise AssertionError("the omen never struck")


def refill(easy=False, force=0):
    """#1659: crossing into Act II adds HY_PHASE_HP to the core, up to its
    latched maximum, on Normal; Easy and the authored fight (hb_force 0xFF)
    add nothing. Returns (HP set, HP after the act, the maximum)."""
    pb, boss = enter_boss(7, keep_open=True, easy=easy)
    try:
        top = pb.memory[boss + 23] or pb.memory[boss + 14]
        hp = top * 3 // 4 - 2
        pb.memory[FORCE] = force
        pb.memory[boss + 14] = hp
        for _ in range(6):
            pb.memory[FORCE] = force
            pb.memory[IFRAMES] = 255
            pb.tick()
        assert pb.memory[ACT] == 1, f"no Act II (act {pb.memory[ACT]})"
        return hp, pb.memory[boss + 14], top
    finally:
        pb.stop(save=False)


def main():
    SHOTS.mkdir(exist_ok=True)
    worst = reachability()
    phase = const("HY_PHASE_HP")
    r_set, r_got, r_top = refill()
    assert r_got == min(r_top, r_set + phase), (
        f"Normal Act II refill: {r_set} -> {r_got}, want {min(r_top, r_set + phase)} (max {r_top})")
    e_hp, e_got, _ = refill(easy=True)
    assert e_got == e_hp, f"Easy refilled at Act II: {e_hp} -> {e_got}"
    f_hp, f_got, _ = refill(force=0xFF)
    assert f_got == f_hp, f"the authored fight (hb_force 0xFF) refilled: {f_hp} -> {f_got}"
    pb, boss = enter_boss(7, keep_open=True)
    try:
        top = pb.memory[boss + 23] or pb.memory[boss + 14]
        hp = top * 3 // 4 - 2
        run(pb, boss, 120, hp)
        assert pb.memory[ACT] == 1, f"no Act II (act {pb.memory[ACT]})"
        n = toads(pb)
        assert 1 <= n <= 2, f"the withered head sprouted {n} Hydralings, want 1-2"

        # 1. Blood Rain in Act II.
        rain = False
        for _ in range(300):
            run(pb, boss, 1, hp)
            if BF_LAVA in [pb.memory[BF_KIND + k] for k in range(4)]:
                rain = True
                break
        assert rain, "no Blood Rain in Act II"
        pb.screen.image.save(SHOTS / "hydra-blood-rain.png")

        # 2. Bloodtide: islands calm; on one the hero is spared.
        tide(pb, boss, hp)
        for x in ISL_X:
            assert attr(pb, x + 1, ISL_Y + 1) & 7 == CRYSTAL_PAL, f"island {x} is not safe-coloured"
        assert toads(pb) == 0, "the Hydralings outlived the omen"
        pb.screen.image.save(SHOTS / "hydra-bloodtide-omen.png")
        frames, got = run_omen(pb, boss, hp, (ISL_X[0] + 2, ISL_Y + 2))
        assert frames + 8 >= OMEN, f"omen {frames + 8} ticks, want {OMEN}"
        assert got == 10, f"a hero on an island was struck: hp {got}"
        run(pb, boss, 150, hp)

        # 3. In the open: one heart.
        tide(pb, boss, hp)
        _, got = run_omen(pb, boss, hp, (3, 7))
        assert got == 2, f"Bloodtide left {got} half-hearts, want 2"
        run(pb, boss, 150, hp)

        # 4. A tenth torn away breaks the tide.
        tide(pb, boss, hp)
        cut = hp - top // 10 - 2
        pb.memory[boss + 14] = cut
        pb.memory[HP] = 10
        hero_at_tile(pb, 3, 7)
        pb.memory[IFRAMES] = 0
        pb.tick()
        pb.tick()
        assert pb.memory[DOOM] != 1, "a torn Hydra kept its tide"
        assert pb.memory[HP] == 10, f"the broken tide still struck: hp {pb.memory[HP]}"
        run(pb, boss, 100, cut)

        # 5. Wall vents in Act IV (#1909: they were in Act III too).
        hp = top // 4 - 2
        vents = False
        for _ in range(700):
            run(pb, boss, 1, hp, (3, 9))
            if pb.memory[ACT] == 3 and BF_WALL in [pb.memory[BF_KIND + k] for k in range(4)]:
                vents = True
                break
        assert pb.memory[ACT] == 3, f"no Act IV (act {pb.memory[ACT]})"
        assert vents, "no wall vent in Act IV"
        pb.screen.image.save(SHOTS / "hydra-wall-vent.png")
    finally:
        pb.stop(save=False)
    print(f"[hydra-bar] PASS Act II refill {r_set} -> {r_got} of {r_top} (none on Easy or the "
          f"authored fight); Bloodtide (islands safe, open -> one heart, a torn Hydra breaks it), "
          f"Blood Rain in Act II, wall vent in Act IV, Hydralings at Act II; worst island walk "
          f"{worst} px of a {OMEN}-tick omen")


if __name__ == "__main__":
    main()
