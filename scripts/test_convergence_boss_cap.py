#!/usr/bin/env python3
"""Live-ROM regression: Spirit Convergence and Rift Armor damage contracts."""
from test_boss_identity import EN, PL, RS, addr, enter_boss
from quintra_harkstone import keep_open as keep_core_open


ENTITY_SIZE = 28
ENT_PROJECTILE = 1
EF_ACTIVE_ALIVE = 0x03
EF_PLAYER_PROJ = 0x10
PROJ_FLAG_CONVERGENCE = 0x01


def setup_shot(pb, address, x, y, *, convergence=False):
    # This harness writes a projectile directly into a slot which may have
    # belonged to an enemy moments earlier. Mirror entity_spawn()'s zero-fill
    # so future projectile metadata cannot inherit that body's scratch bytes.
    for offset in range(28):
        pb.memory[address + offset] = 0
    pb.memory[address] = ENT_PROJECTILE
    pb.memory[address + 1] = EF_ACTIVE_ALIVE | EF_PLAYER_PROJ
    pb.memory[address + 3] = x
    pb.memory[address + 7] = y
    pb.memory[address + 10] = 0
    pb.memory[address + 11] = 0
    pb.memory[address + 14] = 1
    pb.memory[address + 16] = 90
    pb.memory[address + 20] = PROJ_FLAG_CONVERGENCE if convergence else 0
    pb.memory[address + 25] = 0x77
    pb.memory[address + 26] = 7


def hit_boss(*, convergence, stage=0, easy=False):
    pb, boss = enter_boss(stage, keep_open=True)
    keep_core_open(pb, stage)     # Harkstone (#1445): its shut stone eats shots
    # The Void Lord's first update lands 26 frames after enter_boss returns;
    # shots placed before it measured 0 damage. boss_tick records max HP in
    # ai_data[6] on that first update, so wait for it.
    for _ in range(120):
        if pb.memory[boss + 23]:
            break
        pb.tick()
    # Difficulty is run_state offset 26. The boss and its arena are already
    # progression-matched; switching only this public mode byte isolates the
    # late-Rift-Armor tester assist from checkpoint/player-stat differences.
    pb.memory[RS + 26] = 1 if easy else 0
    # #1657: Harkstone's campaign HP is 255, so 100 is past half and its act
    # change (a stagger that clears the shots) lands in the window: start it
    # at its own latched max instead (still Act I after the chord).
    pb.memory[boss + 14] = pb.memory[boss + 23] if stage == 0 else 100
    if stage in (3, 8):
        # The Frost Wyrm (#1505) regains WY_PHASE_HP when its act advances, and
        # The Unnamer UB_PHASE_HP (#1872). 100 is up to two acts on, and each
        # act gives its own; the second also starts his Refusal (#1910), whose
        # ring holds his health and turns every shot. End that, and set the HP
        # again until it stays, so the window below measures the shots alone.
        still = 0
        for _ in range(240):
            pb.tick()
            if stage == 8:
                pb.memory[addr("_rf_state")] = 0
            still = still + 1 if pb.memory[boss + 14] <= 100 else 0
            if still >= 30:
                break
            if not still:
                pb.memory[boss + 14] = 100
        assert still >= 30, "the acts' health never settled"
        pb.memory[boss + 14] = 100
    # Where he is now: he may have moved on while his health settled.
    boss_x, boss_y = pb.memory[boss + 3], pb.memory[boss + 7]
    # Keep the hero out of the constructed collision and above Last Stand's
    # bonus-damage threshold. Eight shots model the single A+B chord exactly.
    pb.memory[PL + 9] = 144
    pb.memory[PL + 11] = 112
    shot_count = 0
    for index in range(32):
        address = EN + index * ENTITY_SIZE
        if address == boss:
            continue
        setup_shot(pb, address, boss_x, boss_y, convergence=convergence)
        shot_count += 1
        if shot_count == 8:
            break
    before = pb.memory[boss + 14]
    # A boss-entry transition can hand control back during its final
    # presentation frame. Advance through that harmless handoff and any
    # hit-stop, then sample the completed collision sweep.
    for _ in range(20):
        pb.tick()
    after = pb.memory[boss + 14]
    pb.stop(save=False)
    return before - after


def main():
    chord_damage = hit_boss(convergence=True)
    ordinary_damage = hit_boss(convergence=False)
    ember_damage = hit_boss(convergence=False, stage=2)
    frost_damage = hit_boss(convergence=False, stage=3)
    void_damage = hit_boss(convergence=False, stage=8)
    easy_ember_damage = hit_boss(convergence=False, stage=2, easy=True)
    easy_void_damage = hit_boss(convergence=False, stage=8, easy=True)
    # #323: Crystal now caps a hit at 4. The chord's four limiter hits skip
    # the Colossus guard; eight ordinary same-frame shots do not, so only
    # one 4-damage hit is paid for (credit 42, cost 28) and the rest clink.
    assert chord_damage == 16, (
        f"Convergence chord landed {chord_damage} boss damage; expected four 4-damage hits"
    )
    assert ordinary_damage == 4, (
        f"eight ordinary same-frame shots landed {ordinary_damage}, expected one guarded 4"
    )
    # Cinder Rex now replaces generic always-open Rift Armor with its authored
    # five-body furnace armor. The entry formation is closed, so both modes
    # must wait for the bright vent recovery instead of damaging its hidden
    # logical anchor with overlapping burst shots.
    assert ember_damage == 0, (
        f"closed Ember furnace armor leaked {ember_damage} damage"
    )
    # Cap 3 costs 21 credit: two of eight same-frame hits land (#323).
    assert frost_damage == 6, (
        f"Frost Vault guard should pass two capped hits (6), got {frost_damage}"
    )
    assert void_damage == 6, (
        f"Void Lord guard should pass two capped hits (6), got {void_damage}"
    )
    assert easy_ember_damage == 0, (
        "Easy mode bypassed Cinder Rex's closed furnace armor, "
        f"dealing {easy_ember_damage}")
    # Easy caps at 5 (cost 35): one of eight same-frame hits lands.
    assert easy_void_damage == 5, (
        "Easy tester damage should land one guarded five-damage hit, "
        f"got {easy_void_damage}")
    print("[convergence-cap] PASS chord=16; ordinary-eight=4; "
          "closed Cinder armor=0; Normal guarded eight=6; "
          "Easy guarded eight=5")


if __name__ == "__main__":
    main()
