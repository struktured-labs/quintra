#!/usr/bin/env python3
"""Farfold stage relics, slice 2 (#256): the stage 4-6 relics and tier II.

Each knob is measured twice from one cast or one stretch of frames, once
without the relic bit and once with it, so only the perk differs:

- Still Heart (stage 4): Will charges a quarter faster.
- Mire Gland (stage 5): the B tap spell's cooldown is a quarter shorter.
- Gloam Thread (stage 6): the Oath Art cooldown is 64 frames, not 96.
- Attuned (tier II, six relics): the hero's own B ward grows. Flame Ward,
  Stoneskin, Shadow Veil and Thorn Mirror last a quarter longer; Cure heals
  one more half-heart.

The spec aimed Mire Gland and tier II at the class B signatures; B casts the
hero spells since #481, so these hooks sit on the live spell code instead.
"""

from test_magic import (CURE_USED, HEROES, PL_ACTIVE_CHARGE, PL_HP,
                        PL_HP_MAX, PL_IFRAMES, PL_MP, PL_MP_MAX, PL_SHIELD,
                        PL_WILL, RS_BOSSES, RUN, TAP_CD,
                        WARD_TICKS, arena, chord, hold, tap)
from test_will_max import PLAYER, addr, boot

PERKS = RUN + 95                      # run_state.stage_perks, low byte
STILL, MIRE, GLOAM = 1 << 3, 1 << 4, 1 << 5
ATTUNED = 0b111111                    # six relics: tier II
FRACTION = addr("_will_charge_fraction")
LOOPS = addr("_loop_frame_counter")
TAP_CD_BASE = (36, 45, 30, 30, 40)    # magic.c tap_cd[]
# Paired reads of per-frame counters: a lag frame in one run of the pair
# shifts it by one. Every expected gain is 5 or more, except Cure's single
# half-heart, which is a whole HP value and does not tick, so it stays exact.
LAG = 1


def will_gain(pb, perks, frames=60):
    """Will banked, and the loop passes it took: a lag frame (or a pass still
    finishing when the pokes land) must not read as a slower charge."""
    arena(pb)
    pb.memory[PERKS] = perks
    pb.memory[PLAYER + PL_SHIELD] = 0
    pb.memory[PLAYER + PL_WILL] = 0
    pb.memory[FRACTION] = 0
    start = pb.memory[LOOPS]
    pb.tick(frames)
    return pb.memory[PLAYER + PL_WILL], (pb.memory[LOOPS] - start) & 0xFF


def tap_cd(pb, perks):
    arena(pb)
    pb.memory[PERKS] = perks
    tap(pb)
    return pb.memory[TAP_CD]


def oath_cd(pb, perks):
    arena(pb, mp=pb.memory[PLAYER + PL_MP_MAX] - 1)
    pb.memory[RUN + RS_BOSSES] = 0
    pb.memory[PERKS] = perks
    mp = pb.memory[PLAYER + PL_MP]
    chord(pb, True)
    assert pb.memory[PLAYER + PL_MP] == mp - 1, "A+B did not run the Oath"
    return pb.memory[PLAYER + PL_ACTIVE_CHARGE]


def ward(pb, c, perks):
    """The class ward's measured knob, read the same frames after release."""
    arena(pb)
    pb.memory[PERKS] = perks
    if c == 2:
        pb.memory[PLAYER + PL_IFRAMES] = 0
    if c == 3:
        pb.memory[PLAYER + PL_HP] = pb.memory[PLAYER + PL_HP_MAX] - 6
        pb.memory[CURE_USED] = 0
    hold(pb)
    if c == 1:
        return pb.memory[PLAYER + PL_SHIELD]
    if c == 2:
        # Veil writes the same length to haste and i-frames; i-frames count
        # every frame, haste counts beats (a read can straddle one).
        return pb.memory[PLAYER + PL_IFRAMES]
    if c == 3:
        return pb.memory[PLAYER + PL_HP]
    return pb.memory[WARD_TICKS]


# Expected gain from Attuned per class, at ward level L1 (Will 0).
WARD_GAIN = {
    0: 45,          # Flame Ward 180 -> 225 frames
    1: 90 >> 2,     # Stoneskin guard 90 -> 112
    2: 20 >> 2,     # Shadow Veil haste and i-frames 20 -> 25
    3: 1,           # Cure heals one more half-heart
    4: 30,          # Thorn Mirror 120 -> 150
}


def check(c):
    pb = boot(c)
    name = HEROES[c]
    try:
        (will, n0), (still, n1) = will_gain(pb, 0), will_gain(pb, STILL)
        assert will > 20, f"{name}: Will barely charged ({will})"
        # will_support.c: a quarter of the whole per-frame gain, rounded down.
        gain = 16 + pb.memory[PLAYER + 7]
        want = will * (gain + (gain >> 2)) / gain * n1 / n0
        assert abs(still - want) <= 2, (
            f"{name}: Still Heart Will {will} in {n0} passes -> {still} in "
            f"{n1}, want {want:.1f}")

        plain, mire = tap_cd(pb, 0), tap_cd(pb, MIRE)
        assert abs(plain - mire - (TAP_CD_BASE[c] >> 2)) <= LAG, (
            f"{name}: Mire Gland tap cooldown {plain} -> {mire}")

        plain, gloam = oath_cd(pb, 0), oath_cd(pb, GLOAM)
        assert abs(plain - gloam - 32) <= LAG, f"{name}: Gloam Oath cooldown {plain} -> {gloam}"

        five, six = ward(pb, c, 0b011111), ward(pb, c, ATTUNED)
        assert abs(six - five - WARD_GAIN[c]) <= (0 if c == 3 else LAG), (
            f"{name}: Attuned ward knob {five} -> {six}, want +{WARD_GAIN[c]}")
        print(f"[stage-perks-2] {name}: Will {will} -> {still}, tap cd -"
              f"{TAP_CD_BASE[c] >> 2}, Oath cd -32, Attuned ward "
              f"{five} -> {six}")
    finally:
        pb.stop(save=False)


def main():
    for c in range(len(HEROES)):
        check(c)
    print("[stage-perks-2] PASS Still Heart, Mire Gland, Gloam Thread and "
          "the Attuned ward for all five heroes")


if __name__ == "__main__":
    main()
