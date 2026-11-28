#!/usr/bin/env python3
"""ROM contract: common combat relics visibly mutate Wolfkin's live A attack."""

from test_will_max import boot, clear_arena, PLAYER, ENTITIES

# generated items[] indices: PowerStone 12, Swift Fang 17, VampSigil 19.
ITEM_POWER_STONE = 12
ITEM_SWIFT_FANG = 17
ITEM_VAMP_SIGIL = 19

# entity_t: palette is +13, hitbox +25, damage +26.
# Longblade segments keep SPR_SWORD_PROP's VRAM-bank bit (0x08). Relic
# palettes therefore sit at 0x0C (power/blood red) and 0x0D (swift gold),
# not the bank-0 values 4 and 5 used by traveling Fang shots.
PAL_POWER_BLOOD = 0x0C
PAL_SWIFT = 0x0D
HITBOX_POWER = 0x99
# Stab is weapon + atk + 6. Wolfkin starts at atk 2, weapon 1 -> 9;
# each of these relics also grants +1 ATK -> 10.
STAB_DMG_WITH_RELIC = 10


def traits_addr():
    from test_will_max import addr
    return addr("_g_player_attack_traits")


def collect_item(pb, item_index):
    clear_arena(pb)
    e = ENTITIES
    for i in range(32 * 28):
        pb.memory[ENTITIES + i] = 0
    e_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
    e_y = pb.memory[PLAYER + 11] | (pb.memory[PLAYER + 12] << 8)
    pb.memory[e] = 3
    pb.memory[e + 1] = 0x03
    raw_x = (e_x + 5) << 8
    raw_y = (e_y + 9) << 8
    for i in range(4):
        pb.memory[e + 2 + i] = (raw_x >> (i * 8)) & 0xFF
        pb.memory[e + 6 + i] = (raw_y >> (i * 8)) & 0xFF
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 60
    pb.memory[e + 17] = 3       # PICKUP_ITEM
    pb.memory[e + 18] = item_index
    pb.memory[e + 25] = 0x66
    for _ in range(8):
        pb.tick(1)
        if pb.memory[e] == 0:
            return
    raise AssertionError(f"item index {item_index} was not collected")


def directed_stab(pb):
    clear_arena(pb)
    pb.memory[PLAYER + 22] = 0
    pb.memory[PLAYER + 42] = 0
    pb.button_press("right")
    pb.button_press("a")
    pb.tick(3)
    pb.button_release("a")
    pb.button_release("right")
    return next(ENTITIES + i * 28 for i in range(32)
                if pb.memory[ENTITIES + i * 28] == 1
                and pb.memory[ENTITIES + i * 28 + 1] & 0x10)


def main():
    traits = traits_addr()

    power = boot(0)
    collect_item(power, ITEM_POWER_STONE)
    assert power.memory[traits] & 1
    shot = directed_stab(power)
    assert power.memory[shot + 25] == HITBOX_POWER, (
        f"PowerStone did not broaden the Longblade: hitbox="
        f"{power.memory[shot + 25]:#x}")
    assert power.memory[shot + 13] == PAL_POWER_BLOOD and (
        power.memory[shot + 26] == STAB_DMG_WITH_RELIC), (
        f"PowerStone did not stain/strengthen the Longblade: "
        f"pal={power.memory[shot + 13]:#x} dmg={power.memory[shot + 26]}")
    power.stop(save=False)

    swift = boot(0)
    collect_item(swift, ITEM_SWIFT_FANG)
    assert swift.memory[traits] & 2
    shot = directed_stab(swift)
    assert swift.memory[shot + 13] == PAL_SWIFT and (
        swift.memory[shot + 26] == STAB_DMG_WITH_RELIC), (
        f"Swift Fang did not gild/strengthen the Longblade: "
        f"pal={swift.memory[shot + 13]:#x} dmg={swift.memory[shot + 26]}")
    swift.stop(save=False)

    blood = boot(0)
    collect_item(blood, ITEM_VAMP_SIGIL)
    assert blood.memory[traits] & 4
    shot = directed_stab(blood)
    assert blood.memory[shot + 13] == PAL_POWER_BLOOD and (
        blood.memory[shot + 26] == STAB_DMG_WITH_RELIC), (
        f"VampSigil did not stain its strengthened Longblade: "
        f"pal={blood.memory[shot + 13]:#x} dmg={blood.memory[shot + 26]}")
    blood.stop(save=False)
    print("[attack-relics] PASS Power width + Swift gold + Vamp stain on Longblade")


if __name__ == "__main__":
    main()
