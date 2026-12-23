#!/usr/bin/env python3
"""Tier timing, stat scaling, controls, and all champion attack shapes."""

from test_will_max import (
    PLAYER, ENTITIES, ENTITY_SIZE, WILL_OFFSET, LEVEL_OFFSET,
    addr, boot, clear_arena, dive_blade, fire_right, player_shots, press,
)
from quintra_tmp import tmp_path  # never /tmp (#1073)

# The run seed is loop_frame_counter at the confirming A. Pin it to main's
# value (beta89 menus reach A at 189), so a slower menu frame on a branch
# rolls the same arena instead of one where Mute meets a Will source (#572).
BOOT_CLOCK = 189


def main():
    pb = boot(0, clock=BOOT_CLOCK)
    clear_arena(pb)
    counter = [0]
    symbol = addr("_will_charge_tick")
    pb.hook_register(symbol >> 16, symbol & 0xFFFF,
                     lambda counts: counts.__setitem__(0, counts[0] + 1), counter)
    for speed in (0, 3, 4, 12, 30):
        pb.memory[PLAYER + 7] = speed
        pb.memory[PLAYER + 44] = 7
        pb.memory[PLAYER + LEVEL_OFFSET] = 0
        pb.memory[PLAYER + WILL_OFFSET] = 0
        pb.memory[addr("_will_charge_fraction")] = 0
        previous = 0
        start = counter[0]
        for level in range(1, 5):
            for _ in range(1600):
                pb.memory[PLAYER + 15] = 120
                pb.tick()
                if pb.memory[PLAYER + LEVEL_OFFSET] == level:
                    break
            else:
                raise AssertionError(("tier never filled", speed, level))
            duration = counter[0] - start
            expected = (90 + 30 * (level - 1)) * 40 / (16 + min(speed, 12))
            assert abs(duration - expected) <= 2, (speed, level, duration, expected)
            assert duration > previous, ("higher tier not slower", speed, level)
            previous, start = duration, counter[0]
        pb.tick(30)
        assert pb.memory[PLAYER + LEVEL_OFFSET] == 4
    pb.stop(save=False)

    pb = boot(0, clock=BOOT_CLOCK)
    clear_arena(pb)
    pb.memory[PLAYER + 44] = 7
    pb.memory[PLAYER + LEVEL_OFFSET] = 2
    pb.memory[PLAYER + WILL_OFFSET] = 45
    pb.memory[addr("_player_status_kind")] = 7
    pb.memory[addr("_player_status_ticks")] = 255
    pb.tick(30)
    assert pb.memory[PLAYER + WILL_OFFSET] == 45, "Mute charged Will"
    press(pb, "a")
    assert pb.memory[PLAYER + LEVEL_OFFSET] == 2, "Mute stole stored tiers"
    pb.memory[addr("_player_status_kind")] = 0
    pb.memory[addr("_player_status_ticks")] = 0
    press(pb, "start")
    frozen = (pb.memory[PLAYER + LEVEL_OFFSET], pb.memory[PLAYER + WILL_OFFSET])
    pb.tick(120)
    assert frozen == (pb.memory[PLAYER + LEVEL_OFFSET], pb.memory[PLAYER + WILL_OFFSET]), \
        "Pack charged Will"
    press(pb, "b")
    assert pb.memory[PLAYER + LEVEL_OFFSET] == 2, "Pack resume lost tiers"
    pb.stop(save=False)

    pb = boot(0, clock=BOOT_CLOCK)
    for owned, cap in ((0, 1), (1, 2), (2, 2), (3, 3), (7, 4), (8, 1)):
        clear_arena(pb)
        pb.memory[PLAYER + 44] = owned
        pb.memory[PLAYER + 7] = 5
        pb.memory[PLAYER + LEVEL_OFFSET] = 0
        pb.memory[PLAYER + WILL_OFFSET] = 0
        for _ in range(1300):
            pb.memory[PLAYER + 15] = 120
            pb.tick()
        assert pb.memory[PLAYER + LEVEL_OFFSET] == cap, (owned, cap)
        if cap == 4:
            pb.screen.image.save(tmp_path('quintra-will-tier4.png'))
    pb.stop(save=False)

    # Wolfkin's Moonfang counts include the Will wave's three crescent
    # pieces at every tier (2026-11-12 Will wave spec).
    for hero in range(5):
        pb = boot(hero, clock=BOOT_CLOCK)
        previous = 0
        if hero == 3:
            # Capture a regular A shot to compare velocity, pierce,
            # kind, hitbox and damage at each Tide Vortex tier.
            clear_arena(pb)
            pb.memory[PLAYER + LEVEL_OFFSET] = 0
            pb.memory[PLAYER + WILL_OFFSET] = 20
            fire_right(pb)
            normal, = player_shots(pb)
            fields = (10, 11, 14, 21, 25, 26)
            baseline = tuple(pb.memory[normal + i] for i in fields)
            assert 0 < baseline[0] < 128 and baseline[1] == 0
        # Tide Vortex adds a carrier to the regular A shot.
        # Max-Will v2 (2026-11-17): Sauran, Corvin and Vespine are one
        # carrier at every tier too; tiers add damage and reach.
        expected_shots = ((6, 8, 10, 11), (1, 1, 1, 1), (1, 1, 1, 1),
                          (2, 2, 2, 2), (1, 1, 1, 1))[hero]
        for level in range(1, 5):
            clear_arena(pb)
            pb.memory[PLAYER + 44] = 7
            pb.memory[PLAYER + LEVEL_OFFSET] = level
            pb.memory[PLAYER + WILL_OFFSET] = 20
            mp = pb.memory[PLAYER + 4]
            fire_right(pb)
            shots = player_shots(pb)
            if hero == 0:
                # The Sword Dive's parented blade (#438) is the same four
                # pieces at every tier; the tier ladder is the fan.
                blade = dive_blade(pb, shots)
                assert len(blade) == 4, (hero, level, "dive blade", len(blade))
                shots = [s for s in shots if s not in blade]
            assert hero != 0 or len(shots) > previous, (
                hero, level, len(shots), previous)
            assert len(shots) == expected_shots[level - 1], (hero, level, len(shots))
            if hero == 3:
                aimed, = [s for s in shots if pb.memory[s + 23] != 0xF0]
                actual = tuple(pb.memory[aimed + i] for i in fields)
                assert actual == baseline, (level, actual, baseline)
            previous = len(shots)
            assert pb.memory[PLAYER + LEVEL_OFFSET] == 0, (hero, level)
            assert pb.memory[PLAYER + 4] == mp, "Will spent MP"
        clear_arena(pb)
        pb.memory[PLAYER + LEVEL_OFFSET] = 2
        pb.memory[PLAYER + WILL_OFFSET] = 20
        pb.memory[PLAYER + 19] = 0
        pb.memory[PLAYER + 4] = pb.memory[PLAYER + 3]
        pb.button_press("a")
        pb.button_press("b")
        pb.tick(12)
        pb.button_release("a")
        pb.button_release("b")
        assert pb.memory[PLAYER + 4] == 0, "A+B lost Convergence"
        assert pb.memory[PLAYER + LEVEL_OFFSET] == 2, "A+B spent Will"
        pb.stop(save=False)

    pb = boot(0, clock=BOOT_CLOCK)
    clear_arena(pb)
    pb.memory[PLAYER + LEVEL_OFFSET] = 1
    pb.memory[PLAYER + WILL_OFFSET] = 90
    for slot in range(32):
        base = ENTITIES + slot * ENTITY_SIZE
        pb.memory[base] = 4
        pb.memory[base + 1] = 1
        pb.memory[base + 16] = 255
    press(pb, "a", held=2, released=1)
    assert pb.memory[PLAYER + LEVEL_OFFSET] == 1, "full entity table stole Will"
    pb.stop(save=False)
    print("[will-tiers] PASS timing, SPD cap, five heroes x four tiers, A+B, capacity")


if __name__ == "__main__":
    main()
