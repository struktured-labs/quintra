# Duskharrow's black holes (#1907)

Status: **built** (`src/game/dusk_voids.c`, `scripts/test_dusk_voids.py`). Numbers below
are the built ones; what changed from the first drawing is under "Difficulty".

## Why

From Act II on, Duskharrow can't be attacked for about 40% of the fight
(measured with the pilot, 9 fights, 3 heroes). Nearly all of that is the Soul
Link, when the HUD says NO ATK. It comes about every 280 frames. The floor has
nothing on it then, so the player only waits.

## What happens

1. The link's warning starts. **A spot cracks and pulses** for 60 ticks (two, from
   Act III on, while there is room for two).
2. It opens as a **black hole**, 3x3 tiles, dark and turning.
3. It stays for 14 seconds in Act II, where it is alone, and about 8 in Acts III
   and IV, long after he can be attacked again. There, each link opens one new
   hole and the oldest closes.

| | Act I | Act II | Act III | Act IV | Easy |
|---|---|---|---|---|---|
| New holes a link | 0 | 1, when none is open | 2, then 1 | 2, then 1 | as Act II |
| Open at once, at most | 0 | 1 | 2 | 2 | 1 |

Act I has none, because he can always be attacked there.

## Rules

- **Warning:** 60 ticks (Easy 90), in the cracked look every boss's floor
  patches have. An average player reacts in 21 ticks, and the slowest hero
  walks out from the middle in about 15. That leaves 24 to spare.
- **Damage:** a whole heart on touch, without the stage's usual relief (42%
  here), which would make some touches free; and one more for every second the hero stays
  (Easy: half). It hits only inside the round shape, tested at the feet. The
  corners are free. A ward or a dodge-dash avoids it, as with other hits.
- **Where:** of a pair, one is the free spot nearest the hero, so standing still
  never works, and one is random among those on screen. Single holes take turns.
- **Always a way through:** there are only 12 possible spots, in a 4 by 3 grid.
  The lanes between them are two or three tiles wide, and stay open even if
  every spot is taken.
- **Harvest:** every hole closes before the Harvest's omen, and none opens
  during it. The Doom Strike's safe squares have the floor to themselves.
- **Nightfall:** the four corner spots stay shut, so no hole opens within a step
  of a lantern.
- **The end:** all holes close at an act change and when he dies.

## Replaces the shadow pools

Acts III and IV already open small flat dark squares on the hero's trail
(2x2 tiles, 2 seconds). The black holes take their place, so the fight has one
kind of dark spot to learn, not two.

## Drawing

- Background tiles only, no sprites: his scanlines are full (#1896), and
  bullets are always drawn on top.
- Nine tiles (VRAM bank 1, ids 100 to 108), four pictures for the turning.
- Palette slot 3, which only two door tiles use in this room. The doors turn
  violet while he lives, and get their colours back when he dies.
- Agreed with lane 3 (#1906): it uses tiles 36 and 37 and slots 0 and 2.

## Sound

Lane 1's shared pair (#1903): the wind-up at the cracks, the release as they
open.

## Difficulty

Average pilot, two sets of 80 fights on the same seeds (8101 to 8116 and 8201 to
8216), by the most holes open at once in Acts II, III and IV:

| None | 2, 3, 3 | 2, 2, 2 | 1, 2, 2 |
|---|---|---|---|
| 71 wins of 160 | 38 | 46 | 52, and 55 as built (a lone hole stays its full time) |

The first drawing (4, 5, 6) won 15 of 80 on the first set, against 37 without
holes. The goal is about one in three, so 1, 2, 2 it is. The holes themselves
hardly ever hit: 6 times in 40 fights, against 368 other hits. What they take is
the room his bullets need.

## Tests

- 60 ticks of warning before any damage; damage only inside the round shape
- never more than the limit; the oldest closes first
- with all 12 spots taken, every free cell can still be reached
- no hole during the omen, over a lantern, or left after an act change or his
  death; the floor and the door colours are exactly restored
- holes are back after the Pack and the Compass
- no more sprites than before, and no slower frames

Picture: `~/projects/quintra-artifacts/lane5/1907/spec.png`, a mock-up over real frames.
