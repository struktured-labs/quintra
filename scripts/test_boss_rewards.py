#!/usr/bin/env python3
"""Live-ROM regression: a saturated boss kill still pays every guaranteed reward."""
from test_boss_identity import EN, PL, addr, enter_boss
from quintra_harkstone import keep_open as keep_core_open


ENTITY_SIZE = 28
ENT_PROJECTILE = 1
ENT_PICKUP = 3
EF_ACTIVE_ALIVE = 0x03
EF_PLAYER_PROJ = 0x10
PICKUP_HEART_HALF = 0
PICKUP_COIN_5 = 2
PICKUP_ITEM = 3
IRON_HEART = 10      # items[] index; no Colossus drops one since #1276
MUSIC = addr("_music_track_id")
SCREEN = addr("_loop_current_screen")


def cgb_palette(pb, index_register, data_register, slot):
    result = []
    for offset in range(8):
        pb.memory[index_register] = slot * 8 + offset
        result.append(pb.memory[data_register])
    return tuple(result)


def press(pb, button):
    pb.button_press(button)
    for _ in range(5): pb.tick()
    pb.button_release(button)
    for _ in range(10): pb.tick()


def setup_projectile(pb, address, x, y, player_owned=False):
    pb.memory[address] = ENT_PROJECTILE
    pb.memory[address + 1] = EF_ACTIVE_ALIVE | (EF_PLAYER_PROJ if player_owned else 0)
    pb.memory[address + 3] = x
    pb.memory[address + 7] = y
    pb.memory[address + 10] = 0
    pb.memory[address + 11] = 0
    pb.memory[address + 14] = 1
    pb.memory[address + 16] = 90  # survive entity_update until combat resolves
    pb.memory[address + 25] = 0x77
    pb.memory[address + 26] = 1


def relic_for_class(class_id, stage=0):
    """Kill a live stage boss after selecting the supplied runtime champion ID."""
    pb, boss = enter_boss(stage, keep_open=True)
    keep_core_open(pb, stage)     # Harkstone (#1445): its shut stone eats shots
    pb.memory[PL] = class_id
    pb.memory[boss + 14] = 1
    shot = next(EN + index * ENTITY_SIZE for index in range(32)
                if EN + index * ENTITY_SIZE != boss)
    setup_projectile(pb, shot, pb.memory[boss + 3], pb.memory[boss + 7], player_owned=True)
    pb.memory[PL + 9] = 144
    pb.memory[PL + 11] = 112
    for _ in range(20):
        pb.tick()
    relics = [pb.memory[EN + index * ENTITY_SIZE + 18]
              for index in range(32)
              if pb.memory[EN + index * ENTITY_SIZE] == ENT_PICKUP
              and pb.memory[EN + index * ENTITY_SIZE + 1] & 1
              and pb.memory[EN + index * ENTITY_SIZE + 17] == PICKUP_ITEM]
    pb.stop(save=False)
    # The class relic only: no heart container since #1276 (max HP comes
    # from secrets), and no class pool holds the Iron Heart.
    assert len(relics) == 1 and IRON_HEART not in relics, (
        f"class {class_id} spawned items {relics}")
    return relics[0]


def main():
    pb, boss = enter_boss(0, keep_open=True)
    keep_core_open(pb)
    boss_x, boss_y = pb.memory[boss + 3], pb.memory[boss + 7]
    pb.memory[boss + 14] = 1
    # The post-fight recovery beat is distinct from physical floor hearts:
    # park the hero away from rewards and prove the clear itself restores one
    # heart, capped by normal max-HP rules.
    pb.memory[PL + 2] = 4

    # Fill every other slot with real hostile projectiles, then use one of
    # those slots as the lethal player shot. Before the regression fix, the
    # live boss and its full bullet storm left no room for its reward drops.
    shot = None
    for index in range(32):
        address = EN + index * ENTITY_SIZE
        if address == boss:
            continue
        setup_projectile(pb, address, 8, 8)
        if shot is None:
            shot = address
    assert shot is not None
    setup_projectile(pb, shot, boss_x, boss_y, player_owned=True)

    # Keep the hero away from the parked hostile shots. Let the cartridge
    # advance through any transition/hit-stop frames before the next combat
    # sweep; pickups remain fresh enough that their ordinary timers cannot
    # obscure the assertion.
    pb.memory[PL + 9] = 144
    pb.memory[PL + 11] = 112
    for _ in range(20):
        pb.tick()

    kinds = []
    relic_indices = []
    hostile_shots = 0
    boss_active = False
    for index in range(32):
        address = EN + index * ENTITY_SIZE
        active = pb.memory[address + 1] & 1
        if active and pb.memory[address] == ENT_PICKUP:
            kinds.append(pb.memory[address + 17])
            if pb.memory[address + 17] == PICKUP_ITEM:
                relic_indices.append(pb.memory[address + 18])
        if active and pb.memory[address] == ENT_PROJECTILE \
                and not (pb.memory[address + 1] & EF_PLAYER_PROJ):
            hostile_shots += 1
        if active and pb.memory[address] == 2 and pb.memory[address + 17] == 1:
            boss_active = True

    assert not boss_active, (
        "lethal shot did not retire the large boss "
        f"(hp={pb.memory[boss + 14]} type={pb.memory[boss]} "
        f"shot_type={pb.memory[shot]} shot_hp={pb.memory[shot + 14]} "
        f"shot_flags={pb.memory[shot + 1]:02x})"
    )
    assert hostile_shots == 0, "boss-death bullet clear left hostile shots alive"
    assert pb.memory[PL + 2] == 6, (
        f"boss clear did not grant its one-heart recovery: hp={pb.memory[PL + 2]}")
    assert kinds.count(PICKUP_HEART_HALF) >= 2, f"missing boss hearts: {kinds}"
    assert kinds.count(PICKUP_COIN_5) >= 2, f"missing boss coins: {kinds}"
    assert kinds.count(PICKUP_ITEM) == 1, f"missing relic, or an extra item: {kinds}"
    assert IRON_HEART not in relic_indices, (
        f"#1276: a Colossus left a heart container: {relic_indices}")
    assert relic_indices[0] in (12, 13, 16), (
        f"Wolfkin boss reward ignored its combat-relic pool: {relic_indices}")
    assert pb.memory[MUSIC] == 19, "boss clear did not resolve to victory music"
    arena_floor = cgb_palette(pb, 0xFF68, 0xFF69, 0)
    assert arena_floor == (0x21, 0x0C, 0x83, 0x1C,
                           0xE6, 0x28, 0xAC, 0x41), arena_floor
    press(pb, "start")
    assert pb.memory[SCREEN] == 9, "cleared arena did not open Pack"
    press(pb, "b")
    # The resume rebuilds behind the #1029 veil; read colours once it lifts.
    veil = addr("_palette_veil")
    for _ in range(120):
        if pb.memory[SCREEN] == 5 and not pb.memory[veil]:
            break
        pb.tick()
    assert pb.memory[SCREEN] == 5, "Pack did not resume cleared arena"
    assert pb.memory[MUSIC] == 19, "Pack resume replaced boss victory music"
    assert cgb_palette(pb, 0xFF68, 0xFF69, 0) == arena_floor, (
        "Pack resume leaked the next stage's floor palette into cleared arena")
    pb.stop(save=False)

    pools = {
        0: (12, 13, 16),   # #1276: Tough Skin, not the Iron Heart
        1: (13, 16, 19),
        2: (12, 15, 13),
        3: (12, 15, 16),
        4: (12, 13, 15),
    }
    chosen = {class_id: relic_for_class(class_id) for class_id in pools}
    assert all(chosen[class_id] in pool for class_id, pool in pools.items()), (
        f"boss relic affinity drifted: {chosen}")
    print(f"[boss-rewards] PASS recovery + saturated rewards; affinity {chosen}")


if __name__ == "__main__":
    main()
