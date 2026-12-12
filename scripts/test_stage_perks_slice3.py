#!/usr/bin/env python3
"""Farfold stage relics, slice 3 (#256): the stage 7-9 relics, tier III.

Each knob is measured with and without its relic bit, so only the perk
differs:

- Sun Censer (stage 7): a Surge Spark lasts 150 frames, not 120, and a
  Capsule's timer starts a quarter longer.
- Red Tithe (stage 8): a kill whose drop byte lands in 187..199 (Normal),
  part of the "nothing" band, drops a half-heart. The byte is pinned by
  seeding rng_state on entry to pickup_roll_drop.
- Rift Core (stage 9): an Oath Art costs no MP.
- Crowned (tier III, all nine): the Farfold Crown revives one lethal hit
  to half HP, after Phoenix Thread, and only once. A run that ends crowned
  sets META_FLAG_FARFOLD_CROWN in the SRAM bank 1 trophy byte.
"""
import random

from test_magic import (HEROES, PL_HP, PL_HP_MAX, PL_IFRAMES, PL_MP,
                        PL_MP_MAX, RS_BOSSES, RUN, arena, chord)
from test_will_max import PLAYER, SCREEN, addr, boot

PERKS = RUN + 95                       # run_state.stage_perks (u16)
SUN, TITHE = 1 << 6, 1 << 7            # low byte
RIFT_HI, CROWN_SPENT_HI = 0x01, 0x02   # high byte: bit 8, bit 9
ALL_LO, ALL_HI = 0xFF, RIFT_HI         # nine relics
ENTITIES = addr("_entities")
SURGE_TICKS = addr("_room_weapon_surge_ticks")
PU_ID, PU_TICKS = addr("_powerup_id"), addr("_powerup_ticks")
RNG = addr("_rng_state")
ROLL_DROP = addr("_pickup_roll_drop")  # bank << 16 | address
PICKUP_HEART_HALF = 0                  # src/game/pickup.h
PICKUP_POWERUP = None                  # read from the capsule test below
ITEM_PHOENIX = 33
PL_INVENTORY = 24
META_TROPHY = 11                       # SRAM bank 1 offset of meta_flags
META_FLAG_FARFOLD_CROWN = 0x08
LAG = 1


def set_perks(pb, lo, hi=0):
    pb.memory[PERKS] = lo
    pb.memory[PERKS + 1] = hi


def put_fix8(pb, at, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[at + i] = (raw >> (i * 8)) & 0xFF


def hero_xy(pb):
    x = pb.memory[PLAYER + 9] | pb.memory[PLAYER + 10] << 8
    y = pb.memory[PLAYER + 11] | pb.memory[PLAYER + 12] << 8
    return x, y


def plant(pb, slot, kind, flags, tile, ai0, ai1=0, hitbox=0x88, dmg=0):
    x, y = hero_xy(pb)
    e = ENTITIES + slot * 28
    for i in range(28):
        pb.memory[e + i] = 0
    pb.memory[e] = kind
    pb.memory[e + 1] = flags
    put_fix8(pb, e + 2, x + 4)
    put_fix8(pb, e + 6, y + 8)
    pb.memory[e + 12] = tile
    pb.memory[e + 16] = 255
    pb.memory[e + 17] = ai0
    pb.memory[e + 18] = ai1
    pb.memory[e + 25] = hitbox
    pb.memory[e + 26] = dmg
    return e


def surge_peak(pb, lo):
    arena(pb)
    set_perks(pb, lo)
    pb.memory[SURGE_TICKS] = 0
    e = plant(pb, 0, 3, 3, 126, 14, hitbox=0x66)    # PICKUP_SURGE, as test_surge
    peak = 0
    for _ in range(30):
        pb.tick()
        peak = max(peak, pb.memory[SURGE_TICKS])
        if not pb.memory[e]:
            break
    assert not pb.memory[e], "Surge Spark was not collected"
    return peak


def capsule_ticks(pb, lo):
    arena(pb)
    set_perks(pb, lo)
    pb.memory[PU_ID] = 0
    pb.memory[PU_TICKS] = 0
    # A Mend Capsule (id 3), planted the way test_powerups drops one.
    e = plant(pb, 0, 3, 3, 35, PICKUP_POWERUP, 3)
    pb.memory[e + 13] = 5
    peak = 0
    for _ in range(30):
        pb.tick()
        if pb.memory[PU_ID] == 3:
            peak = max(peak, pb.memory[PU_TICKS])
    assert peak, "Capsule was not collected"
    return peak


def seed_for_byte(lo, hi):
    """An rng_state whose next xorshift32 byte lies in [lo, hi)."""
    rnd = random.Random(256)
    while True:
        x = rnd.getrandbits(32) or 1
        y = x ^ ((x << 13) & 0xFFFFFFFF)
        y ^= y >> 17
        y ^= (y << 5) & 0xFFFFFFFF
        if lo <= (y & 0xFF) < hi:
            return x


def tithe_drop(pb, lo):
    """Kill one crawler with the drop byte pinned to 193; return the
    pickup kinds left in the room."""
    arena(pb)
    set_perks(pb, lo)
    seed = seed_for_byte(193, 194)
    bank, at = ROLL_DROP >> 16, ROLL_DROP & 0xFFFF

    def pin(_ctx):
        for i in range(4):
            pb.memory[RNG + i] = (seed >> (8 * i)) & 0xFF

    for i in range(1, 31):
        pb.memory[ENTITIES + i * 28] = 0
    pb.hook_register(bank, at, pin, None)
    try:
        enemy = plant(pb, 1, 2, 7, 40, 0, hitbox=0x88)
        pb.memory[enemy + 14] = 1                      # 1 HP
        shot = plant(pb, 2, 1, 0x13, 33, 0, hitbox=0x77, dmg=20)
        pb.memory[shot + 14] = 1
        pb.memory[shot + 16] = 30
        for _ in range(12):
            pb.tick()
            if not pb.memory[enemy]:
                break
        assert not pb.memory[enemy], "synthetic crawler did not die"
        pb.tick(2)
    finally:
        pb.hook_deregister(bank, at)
    return [pb.memory[ENTITIES + i * 28 + 17] for i in range(32)
            if pb.memory[ENTITIES + i * 28] == 3]


def oath_spend(pb, lo, hi):
    arena(pb, mp=pb.memory[PLAYER + PL_MP_MAX] - 1)
    pb.memory[RUN + RS_BOSSES] = 0
    set_perks(pb, lo, hi)
    mp = pb.memory[PLAYER + PL_MP]
    chord(pb, True)
    assert pb.memory[PLAYER + 19], "A+B did not run the Oath"
    return mp - pb.memory[PLAYER + PL_MP]


def lethal_hit(pb):
    """One hostile shot on a 1-HP hero with no i-frames.

    The carry is reset first: Vespine takes a share of each shot (#906), and
    a reset carry always lands the first one, so the hit is lethal for all.
    """
    pb.memory[addr("_colossus_soak_carry")] = 0
    pb.memory[PLAYER + PL_HP] = 1
    pb.memory[PLAYER + PL_IFRAMES] = 0
    plant(pb, 30, 1, 0x05, 33, 0, hitbox=0x66, dmg=2)
    pb.memory[ENTITIES + 30 * 28 + 16] = 60
    for _ in range(30):
        pb.tick()
        if pb.memory[PLAYER + PL_HP] != 1:
            break


def check(c):
    pb = boot(c)
    name = HEROES[c]
    try:
        surge, sun_surge = surge_peak(pb, 0), surge_peak(pb, SUN)
        assert abs(surge - 120) <= LAG and abs(sun_surge - 150) <= LAG, (
            f"{name}: Sun Censer Surge {surge} -> {sun_surge}")
        cap, sun_cap = capsule_ticks(pb, 0), capsule_ticks(pb, SUN)
        assert abs(sun_cap - (cap + (cap >> 2))) <= LAG, (
            f"{name}: Sun Censer Capsule {cap} -> {sun_cap}")

        dull, tithe = tithe_drop(pb, 0), tithe_drop(pb, TITHE)
        assert PICKUP_HEART_HALF not in dull, f"{name}: byte 193 dropped {dull}"
        assert PICKUP_HEART_HALF in tithe, f"{name}: Red Tithe dropped {tithe}"

        cost, free = oath_spend(pb, 0, 0), oath_spend(pb, 0, RIFT_HI)
        assert cost == 1 and free == 0, f"{name}: Oath MP {cost} -> {free}"

        # Crown: after Phoenix Thread, once, to half HP.
        arena(pb)
        set_perks(pb, ALL_LO, ALL_HI)
        inv = PLAYER + PL_INVENTORY
        pb.memory[inv] = ITEM_PHOENIX
        lethal_hit(pb)
        half = (pb.memory[PLAYER + PL_HP_MAX] + 1) // 2
        assert pb.memory[inv] == 0xFF, f"{name}: Phoenix Thread not used first"
        assert not pb.memory[PERKS + 1] & CROWN_SPENT_HI, (
            f"{name}: the Crown fired before Phoenix Thread")
        arena(pb)
        lethal_hit(pb)
        assert pb.memory[PLAYER + PL_HP] == half, (
            f"{name}: Crown left HP {pb.memory[PLAYER + PL_HP]}, want {half}")
        assert pb.memory[PERKS + 1] & CROWN_SPENT_HI, f"{name}: Crown not spent"
        assert pb.memory[PLAYER + PL_IFRAMES] > 60, f"{name}: no revive guard"
        print(f"[stage-perks-3] {name}: Surge {surge}->{sun_surge}, Capsule "
              f"{cap}->{sun_cap}, Tithe heart on "
              f"byte 193, Oath MP {cost}->{free}, Crown revives to {half} "
              f"after Phoenix")
    finally:
        pb.stop(save=False)


def crowned_run_trophy():
    """A crowned run's end sets the trophy bit; an uncrowned one does not."""
    for crowned in (False, True):
        pb = boot(0)
        try:
            arena(pb)
            set_perks(pb, ALL_LO if crowned else 0x7F,
                      ALL_HI | CROWN_SPENT_HI if crowned else 0)
            for _ in range(3):
                lethal_hit(pb)
                if pb.memory[PLAYER + PL_HP] == 0:
                    break
            for _ in range(600):
                pb.tick()
                if pb.memory[SCREEN] not in (5,):
                    break
            pb.tick(240)
            trophy = pb.memory[1, 0xA000 + META_TROPHY]
            got = bool(trophy & META_FLAG_FARFOLD_CROWN)
            assert got == crowned, (
                f"crowned={crowned}: trophy byte {trophy:#04x} "
                f"(screen {pb.memory[SCREEN]})")
        finally:
            pb.stop(save=False)
    print("[stage-perks-3] a crowned run's end sets META_FLAG_FARFOLD_CROWN")


def main():
    global PICKUP_POWERUP
    from test_powerups import PICKUP_POWERUP as kind
    PICKUP_POWERUP = kind
    for c in range(len(HEROES)):
        check(c)
    crowned_run_trophy()
    print("[stage-perks-3] PASS Sun Censer, Red Tithe, Rift Core, the Farfold "
          "Crown and its trophy for all five heroes")


if __name__ == "__main__":
    main()
