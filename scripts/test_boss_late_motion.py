#!/usr/bin/env python3
"""Late-phase locomotion stays with each boss, and Void's blast matches its marks.

The retired shared stepper is simulated here so the east-wall bias stays
visible. Live rooms then check the Frost Wyrm, the Hydra's pinned core, Crystal,
Void anchors, the
Event Horizon boundary, Reaper's linked fan, and the warp-flash duty cycle.
"""
from test_boss_identity import EN, PL, addr, enter_boss, put16

ENTITY = 28
ENT_FX = 4
ENT_PROJECTILE = 1


def pos(pb, entity):
    return (pb.memory[entity + 3] | (pb.memory[entity + 4] << 8),
            pb.memory[entity + 7] | (pb.memory[entity + 8] << 8))


def retired_shared_drift(steps=256):
    """East steps minus west steps of the removed Spider/Hydra stepper."""
    x = 0
    clock = 0
    for _ in range(steps):
        clock = (clock + 1) & 255
        if 64 <= clock < 112:
            continue
        folded = clock & 127
        if folded & 1:
            continue
        x += 1 if folded < 64 else -1
    return x


def half_health(pb, boss):
    maximum = pb.memory[boss + 23] or pb.memory[boss + 14]
    pb.memory[boss + 14] = max(1, maximum // 2)
    # The Unnamer's third act opens with his Refusal (#1910), where he stands
    # still in a ring. test_unnamer_refuse.py has that; here he moves.
    for _ in range(12 if pb.memory[boss + 19] == 8 else 0):
        pb.tick()
        pb.memory[addr("_rf_state")] = 0
    pb.memory[boss + 2] = 1
    # Bits 7 and 5 mark both signature crises spent so the locomotion
    # sample is not frozen inside the warning countdown.
    pb.memory[boss + 20] = (pb.memory[boss + 20] | 0xA1) & 0xBF
    pb.memory[PL + 2] = pb.memory[PL + 1] = 200
    pb.memory[PL + 15] = 255


def track(stage, frames):
    pb, boss = enter_boss(stage, keep_open=True)
    half_health(pb, boss)
    put16(pb, PL + 9, 80)
    put16(pb, PL + 11, 64)
    samples = []
    for _ in range(frames):
        pb.tick()
        samples.append(pos(pb, boss))
    pb.stop(save=False)
    return samples


def flash_duty(start):
    """Hidden frames after the drawer's decrement-then-odd test."""
    hidden = shown = 0
    value = start
    while value:
        value -= 1
        if value & 1:
            hidden += 1
        else:
            shown += 1
    return hidden, shown


def main():
    drift = retired_shared_drift()
    assert drift >= 24, f"retired stepper no longer documents the east pin: {drift}"
    hidden12, shown12 = flash_duty(12)
    hidden4, shown4 = flash_duty(4)
    assert (hidden12, shown12) == (6, 6)
    assert (hidden4, shown4) == (2, 2)
    assert hidden12 / 36 < 0.2

    # #1505: stage 4's Frost Wyrm replaced the blinking Spider. At half HP
    # (Act III) it is under the ice and its core rides the eyes, which glide
    # after the hero (80, 64): never pinned east.
    wyrm = track(3, 400)
    assert len(set(wyrm)) > 4, f"Frost Wyrm late phase never moved: {set(wyrm)}"
    assert wyrm[-1][0] < 200, f"Frost Wyrm pinned east: {wyrm[-1]}"
    assert abs(wyrm[-1][0] - 80) <= 48 and abs(wyrm[-1][1] - 64) <= 48, (
        f"Frost Wyrm's eyes did not hunt the hero: {wyrm[0]} -> {wyrm[-1]}")
    # #1306: the huge Hydra's core is pinned in its coil; its heads move
    # (test_huge_hydra), so the late phase must keep the core in place.
    hydra = track(7, 300)
    assert len(set(hydra)) == 1, f"Hydra core left its coil: {set(hydra)}"
    crystal = track(0, 220)
    wells = {(24, 48), (96, 32), (176, 72)}
    assert wells.intersection(crystal), f"Crystal left its wells: {set(crystal)}"
    void = track(8, 120)
    anchors = {(40, 32), (104, 32), (160, 64), (104, 40)}
    assert len(anchors.intersection(void)) >= 2, f"Void left its anchors: {set(void)}"

    pb, boss = enter_boss(8, keep_open=True)
    half_health(pb, boss)
    center = pos(pb, boss)
    pb.memory[boss + 2] = 3  # half HP is the Void's third act (#318)
    pb.memory[boss + 5] = 0
    pb.memory[boss + 20] |= 0x40
    pb.memory[boss + 18] = 48
    marks = []
    for _ in range(40):
        pb.tick()
        for index in range(32):
            entity = EN + index * ENTITY
            if pb.memory[entity] != ENT_FX:
                continue
            fx = pos(pb, entity)
            marks.append((abs(fx[0] - (center[0] + 12)),
                          abs(fx[1] - (center[1] + 12))))
    assert any(max(dx, dy) >= 90 for dx, dy in marks), \
        f"Event Horizon marks stayed inside the old 50px tell: {marks[:12]}"
    def horizon_probe(offset):
        # Void blinks between anchors on its own clock, so measure from where
        # the body is now and hold it there for the probe: a mid-probe blink
        # would move the ring, not test its radius.
        here = pos(pb, boss)
        put16(pb, PL + 9, here[0] + offset)
        put16(pb, PL + 11, here[1])
        pb.memory[PL + 2] = 80
        pb.memory[PL + 15] = 0
        pb.memory[boss + 20] |= 0x40
        pb.memory[boss + 18] = 2
        for _ in range(6):
            put16(pb, boss + 3, here[0])
            put16(pb, boss + 7, here[1])
            pb.tick()

    horizon_probe(64)
    assert pb.memory[PL + 2] < 80, "64px inside Event Horizon was safe"
    horizon_probe(110)
    assert pb.memory[PL + 2] == 80, \
        f"110px outside Event Horizon still hurt: {pb.memory[PL + 2]}"
    pb.memory[boss + 24] = 4
    # The Void's own anchor jump re-arms this flash at 4 every 36 updates.
    # Restart that hold so the probe measures one decay, not a jump that
    # happens to land inside it.
    pb.memory[boss + 16] = 0  # state_timer
    # The flash steps down once per boss update, and a boss updates on
    # alternate frames, so 4 -> 0 takes 8 frames: sample 10. The first
    # frame may fall before the boss's next update (the update phase moves
    # with unrelated per-frame work), so the decay must start by frame 2.
    seen = []
    for _ in range(10):
        pb.tick()
        seen.append(pb.memory[boss + 24])
    # Either parity: the first decrement lands on frame one or two,
    # depending on which alternate frame the boss updates on.
    assert min(seen[:2]) < 4 and seen[-1] == 0, seen
    assert all(seen[i] >= seen[i + 1] for i in range(len(seen) - 1))
    pb.stop(save=False)

    link = addr("_boss_link_active")
    pb, boss = enter_boss(5, keep_open=True)
    half_health(pb, boss)
    # #1582: Duskharrow is a four-act fight (FOUR_ACTS): half health is
    # Act III, x_frac 3. A 2 here starts the act change, which resets the
    # phase clock before the link window.
    pb.memory[boss + 2] = 3
    pb.memory[boss + 6] = 127
    pb.memory[boss + 5] = 0
    # Duskharrow's volley pause is longer (DK_VOLLEY_SLACK): due
    # the next volley inside this window.
    pb.memory[boss + 18] = 12
    angles = set()
    linked = False
    for _ in range(90):
        pb.tick()
        linked = linked or bool(pb.memory[link])
        if not pb.memory[link]:
            continue
        for index in range(32):
            entity = EN + index * ENTITY
            if pb.memory[entity] != ENT_PROJECTILE:
                continue
            if pb.memory[entity + 1] & 0x10:
                continue
            angles.add(pb.memory[entity + 17])
    assert linked, "Reaper never linked"
    assert len(angles) >= 3, f"linked Reaper did not fan: {sorted(angles)}"
    pb.stop(save=False)
    print(f"[late-motion] PASS retired drift +{drift}px/256, "
          f"flash 12->{hidden12} hidden/{shown12} shown, "
          f"flash 4->{hidden4} hidden/{shown4} shown")


if __name__ == "__main__":
    main()
