# Hexa Dragmar's Doom: the Six-fold Breath (#1586)

> **Changed Dec 25 (#1818):** the heads can be shot down once their own hatchlings are
> cleared: `2026-12-25-hexa-heads.md`. Where this file calls them armour for the whole
> fight, that one holds.

Hexa's Doom Strike, on the shared rules of `2026-12-19-boss-bar-v2.md`
(`game/boss_doom.c`): the same word, throb, flash, hit and ward.

## The attack

- **When.** Once in the second phase, once in the third and once with the
  heart open: 900 ticks into a phase, 300 after the heart opens, and never
  within 1200 ticks (20 s) of the last one. An area attack burns out first.
- **Omen, 210 ticks** (Easy 255, the most the clock holds). The hatchlings go
  back into their heads: still owed, summoned again after. All six mouths open,
  and sparks run from each toward the middle of the hero's quarter. The beast
  glows amber. Nothing else hurts, bodies included.
- **Safe ground.** The coil's open loop round the heart, cells 13..19 x 12..18,
  in the shared calm blue. It is at most 96 px from any corner (120 frames at
  the slowest pace, both axes at once). An edge arrow points to it.
- **Recovery, 60 ticks.** The heads hang; the heart, once open, can be hit.

## The answer

The head nearest the hero has the spotlight and the gold arrow, and for this
once it takes hits: 8 HP (Easy 5), at most 3 a hit. Felled, its lane shuts:
its mouth closes and the calm spreads from the loop out past that head. So the
answer to being caught far out is the head you are caught beside.

## How it fits

- The sanctum draws its floor on BG palette 5 and its marks on 4, so the Doom
  uses those two in this room, through the palette lock.
- The painter lays the safe cells itself (`hexa_bg_calm`): a floor mark that
  skips the heads and the heart. One box, so a shut lane widens that box.
- The painter's state moved from `reach_queue` 614 to 646..666. It sat on the
  Doom's own bytes; 646 is the huge Golem's and Hydra's, never in this room.
- Code is in five small files, by where the banks have room: `hexa_doom.c`
  (clock), `_begin`, `_hit`, `_lane`, and `boss_doom_hurt.c`, split from
  `boss_doom.c`.

`scripts/test_hexa_breath.py` holds the rules.
