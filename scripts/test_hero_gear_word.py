#!/usr/bin/env python3
"""Live-ROM: the hero's gear colour says why it changed (#254).

  * Spendables (Rift Bomb, Echo Chime, Mirror Shard, Antidote, Phoenix
    Thread) do not count toward the colour: seven of them in the Pack and a
    Pack round trip leave the hero at tier 0. Using one used to drop the
    hero a colour at the next door with no word or sound.
  * The first relic turns the hero blue and the HUD says GEAR 1 after the
    relic's own word. The OBJ 1 palette changes.
  * A second relic at the same tier shows no GEAR word.
  * The third relic turns the hero red and says GEAR 2.
  * The Pack portrait wears the earned colour, not the base class palette.
"""

from test_performance import PL, addr, boot_room
from test_pickup_notices import (
    PICKUP_ITEM, clear_entities, prep, record, spawn_on_player, text,
    wait_quiet,
)

TIER = addr("_room_appearance_tier")
SCREEN = addr("_loop_current_screen")
SCREEN_ROOM, SCREEN_PACK = 5, 9
INV = 24
# Inventory holds item ids; floor pickups take items[] indices.
SPENDABLES = [40, 41, 42, 49, 49, 49, 33]
IRON_HEART_ID, SWIFT_FANG_ID = 20, 27
POWER_STONE_IDX, TOUGH_SKIN_IDX = 12, 13


def obj_palette(pb, slot):
    out = []
    for i in range(8):
        pb.memory[0xFF6A] = slot * 8 + i
        out.append(pb.memory[0xFF6B])
    return bytes(out)


def tap(pb, key, hold=4, after=10):
    pb.button_press(key)
    pb.tick(hold)
    pb.button_release(key)
    pb.tick(after)


def pack_round_trip(pb, inspect=None):
    tap(pb, "start", after=40)
    assert pb.memory[SCREEN] == SCREEN_PACK, "START did not open the Pack"
    seen = inspect(pb) if inspect else None
    tap(pb, "b", after=40)
    assert pb.memory[SCREEN] == SCREEN_ROOM, "B did not close the Pack"
    return seen


def pickup(pb, idx, **state):
    prep(pb, **state)
    spawn_on_player(pb, PICKUP_ITEM, idx)
    # Queued notices chain without an idle frame, so this sees them all.
    seen = record(pb, 1500)
    clear_entities(pb)
    wait_quiet(pb)
    return seen


def main():
    pb = boot_room()
    try:
        m = pb.memory
        assert m[TIER] == 0, f"fresh run at tier {m[TIER]}"
        base = obj_palette(pb, 1)

        # 1. Spendables do not raise the colour, even across a refresh.
        prep(pb, inv=SPENDABLES)
        pack_round_trip(pb)
        assert m[TIER] == 0, f"seven spendables gave tier {m[TIER]}"
        assert obj_palette(pb, 1) == base, "spendables recoloured the hero"

        # 2. First relic: blue, named.
        seen = pickup(pb, POWER_STONE_IDX)
        assert m[TIER] == 1, f"first relic gave tier {m[TIER]}"
        assert text("GEAR 1") in seen, f"no GEAR 1 word: {seen}"
        assert seen.index(text("GEAR 1")) > seen.index(text("ATK+1")), seen
        blue = obj_palette(pb, 1)
        assert blue != base, "tier 1 did not change OBJ palette 1"

        # 3. Another relic at the same tier: no GEAR word.
        seen = pickup(pb, TOUGH_SKIN_IDX, inv=[IRON_HEART_ID])
        assert m[TIER] == 1, f"two relics gave tier {m[TIER]}"
        assert not any(s.strip().startswith("GEAR") for s in seen), seen

        # 4. Third relic: red, named.
        seen = pickup(pb, POWER_STONE_IDX, inv=[IRON_HEART_ID, SWIFT_FANG_ID])
        assert m[TIER] == 2, f"three relics gave tier {m[TIER]}"
        assert text("GEAR 2") in seen, f"no GEAR 2 word: {seen}"
        red = obj_palette(pb, 1)
        assert red not in (base, blue), "tier 2 palette not distinct"

        # 5. The Pack portrait wears the earned colour.
        prep(pb, inv=[IRON_HEART_ID, SWIFT_FANG_ID, 22])
        portrait = pack_round_trip(pb, lambda p: obj_palette(p, 1))
        assert portrait == red, (
            f"Pack portrait palette {portrait.hex()} != tier 2 {red.hex()}")
    finally:
        pb.stop(save=False)

    print("[hero-gear-word] PASS spendables stay tier 0; GEAR 1 / GEAR 2 "
          "named on a rise, silent at the same tier; Pack shows the tier")


if __name__ == "__main__":
    main()
