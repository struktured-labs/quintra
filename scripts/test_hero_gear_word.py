#!/usr/bin/env python3
"""Live-ROM: the hero's gear colour says why it changed (#254).

  * Spendables (Rift Bomb, Echo Chime, Mirror Shard, Antidote, Phoenix
    Thread) do not count toward the colour: seven of them in the Pack and a
    Pack round trip leave the hero at tier 0. Using one used to drop the
    hero a colour at the next door with no word or sound.
  * The first relic deepens the hero’s colours and the HUD says GEAR 1 after the
    relic's own word. The OBJ 1 palette changes.
  * A second relic at the same tier shows no GEAR word.
  * The third relic adds markings and says GEAR 2.
  * The Pack portrait wears the earned colour, not the base class palette.
  * Cause, then effect: RELIC1 / RELIC3 before GEAR 1 / GEAR 2, and BOSS 6
    before GEAR 3 when Colossi raised it. The hero blinks white on a rise
    and settles on the new tier's palette.
"""

from test_performance import PL, addr, boot_room
from test_pickup_notices import (
    PICKUP_ITEM, TICKS, clear_entities, hud_text, prep, spawn_on_player,
    text, wait_quiet,
)

TIER = addr("_room_appearance_tier")
BOSSES = addr("_run_state") + 11
# gear_flash_palette (appearance.c) as CGB palette RAM bytes.
WHITE = bytes([0x00, 0x00, 0xFF, 0x7F, 0x94, 0x62, 0xFF, 0x7F])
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
    """Notices shown in order, plus OBJ palette 1 on each of the first 60
    frames (the white blink runs inside them)."""
    prep(pb, **state)
    spawn_on_player(pb, PICKUP_ITEM, idx)
    # Queued notices chain without an idle frame, so this sees them all.
    seen, pals, last, due = [], [], 0, 0
    envelopes = []
    for f in range(1500):
        pb.tick()
        if f < 60:
            pals.append(obj_palette(pb, 1))
            env = pb.memory[0xFF12]
            if not envelopes or env != envelopes[-1]:
                envelopes.append(env)
        t = pb.memory[TICKS]
        if t > last:
            due = 3                 # its letters may come up in the next frame
        if due:
            due -= 1
            if not due:
                seen.append(hud_text(pb))
        last = t
        if not t and seen and f >= 60:
            break
    clear_entities(pb)
    wait_quiet(pb)
    pickup.envelopes = envelopes
    pickup.palettes = pals
    return seen


def before(seen, first, then):
    return (text(first) in seen and text(then) in seen
            and seen.index(text(first)) < seen.index(text(then)))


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

        # 2. First relic: richer colours, named.
        seen = pickup(pb, POWER_STONE_IDX)
        assert m[TIER] == 1, f"first relic gave tier {m[TIER]}"
        assert text("GEAR 1") in seen, f"no GEAR 1 word: {seen}"
        assert seen.index(text("GEAR 1")) > seen.index(text("ATK+1")), seen
        assert before(seen, "RELIC1", "GEAR 1"), f"no RELIC1 cause: {seen}"
        first = obj_palette(pb, 1)
        assert first != base, "tier 1 did not change OBJ palette 1"
        assert any(pickup.envelopes[i:i+3] == [0x92, 0xA2, 0xB2]
                   for i in range(len(pickup.envelopes))), pickup.envelopes
        assert WHITE in pickup.palettes, "no white blink on the tier rise"
        assert pickup.palettes[-1] == first, "blink did not settle on first"

        # 3. Another relic at the same tier: no GEAR word.
        seen = pickup(pb, TOUGH_SKIN_IDX, inv=[IRON_HEART_ID])
        assert m[TIER] == 1, f"two relics gave tier {m[TIER]}"
        assert not any(s.strip().startswith(("GEAR", "RELIC", "BOSS"))
                       for s in seen), seen
        assert WHITE not in pickup.palettes, "blink without a tier rise"

        # 4. Third relic: markings, named.
        seen = pickup(pb, POWER_STONE_IDX, inv=[IRON_HEART_ID, SWIFT_FANG_ID])
        assert m[TIER] == 2, f"three relics gave tier {m[TIER]}"
        assert text("GEAR 2") in seen, f"no GEAR 2 word: {seen}"
        assert before(seen, "RELIC3", "GEAR 2"), f"no RELIC3 cause: {seen}"
        second = obj_palette(pb, 1)
        assert second not in (base, first), "tier 2 palette not distinct"

        # 5. The Pack portrait wears the earned colour.
        prep(pb, inv=[IRON_HEART_ID, SWIFT_FANG_ID, 22])
        portrait = pack_round_trip(pb, lambda p: obj_palette(p, 1))
        assert portrait == second, (
            f"Pack portrait palette {portrait.hex()} != tier 2 {second.hex()}")

        # 6. Six Colossi down: the next refresh names BOSS 6, then GEAR 3.
        m[BOSSES] = 6
        seen = pickup(pb, TOUGH_SKIN_IDX, inv=[IRON_HEART_ID])
        assert m[TIER] == 3, f"six Colossi gave tier {m[TIER]}"
        assert before(seen, "BOSS 6", "GEAR 3"), f"no BOSS 6 cause: {seen}"
    finally:
        pb.stop(save=False)

    print("[hero-gear-word] PASS spendables stay tier 0; RELIC1>GEAR 1, "
          "RELIC3>GEAR 2, BOSS 6>GEAR 3 on a rise with a white blink; silent "
          "at the same tier; Pack shows the tier")


if __name__ == "__main__":
    main()
