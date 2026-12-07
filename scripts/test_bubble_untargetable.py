#!/usr/bin/env python3
"""An unkillable Bubble is never a homing target (#226 item 3).

Wolfkin's Moonfire re-targets the nearest body ahead every 3 frames. With a
Bubble up and ahead of the hero and an ordinary body further down the lane:

  * control: a mortal Bubble draws the fireball (it takes the hit);
  * an immortal Bubble is ignored, and the fireball reaches the body it can
    actually hurt instead of spending itself on an unkillable hazard.
"""
from test_will_max import PLAYER, ENTITIES, boot, clear_arena
from test_will_max_v2 import crawler, get16

ENEMY_BUBBLE = 44
ENEMY_AUX_BUBBLE_IMMORTAL = 0xB7
BUBBLE_SLOT, BODY_SLOT = 6, 10


def cast_moonfire(immortal):
    """Returns (bubble damage, body damage) from one Moonfire cast east."""
    pb = boot(0)
    try:
        clear_arena(pb)
        px = get16(pb, PLAYER + 9)
        py = get16(pb, PLAYER + 11)
        bubble = crawler(pb, BUBBLE_SLOT, px + 30, py - 30)
        pb.memory[bubble + 17] = ENEMY_BUBBLE
        pb.memory[bubble + 19] = ENEMY_AUX_BUBBLE_IMMORTAL if immortal else 0
        body = crawler(pb, BODY_SLOT, px + 70, py + 4)
        pb.memory[PLAYER + 4] = pb.memory[PLAYER + 3]   # full MP
        pb.tick(2)
        b0, h0 = pb.memory[bubble + 14], pb.memory[body + 14]
        pb.button_press("right")
        pb.tick(1)
        pb.button_press("b")
        pb.tick(3)
        pb.button_release("b")
        pb.button_release("right")
        pb.tick(60)
        return b0 - pb.memory[bubble + 14], h0 - pb.memory[body + 14]
    finally:
        pb.stop(save=False)


def main():
    bubble_hit, body_hit = cast_moonfire(immortal=False)
    assert bubble_hit > 0 and body_hit == 0, (
        f"control: Moonfire should home on a mortal Bubble ahead "
        f"(bubble -{bubble_hit}, body -{body_hit})")
    bubble_hit, body_hit = cast_moonfire(immortal=True)
    assert bubble_hit == 0 and body_hit > 0, (
        f"Moonfire homed on the unkillable Bubble instead of the body "
        f"(bubble -{bubble_hit}, body -{body_hit})")
    print(f"[bubble-untargetable] PASS Moonfire skips an unkillable Bubble "
          f"and reaches the body (-{body_hit})")


if __name__ == "__main__":
    main()
