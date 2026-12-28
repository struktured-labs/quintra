# Duskharrow's black holes (#1907)

Status: **built** (`src/game/dusk_voids.c`, `scripts/test_dusk_voids.py`). Numbers below
are the built ones; what changed from the first drawing is under "Difficulty".

## Why

From Act II on, Duskharrow can't be attacked for about 40% of the fight
(measured with the pilot, 9 fights, 3 heroes). Nearly all of that is the Soul
Link, when the HUD says NO ATK. It comes about every 280 frames. The floor has
nothing on it then, so the player only waits.

## What happens

1. The link's warning starts. **Two spots crack and pulse** for 60 ticks.
2. They open as **black holes**, 3x3 tiles, dark and turning.
3. They stay for about 8 seconds in Act II and 12 to 13 in Acts III and IV,
   long after he can be attacked again. Once the limit is reached, each link
   opens one new hole and the oldest closes.

| | Act I | Act II | Act III | Act IV | Easy |
|---|---|---|---|---|---|
| New holes a link | 0 | 2, then 1 | 2, then 1 | 2, then 1 | as Normal |
| Open at once, at most | 0 | 2 | 3 | 3 | 2 |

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

Average pilot, 80 fights on the same seeds (8101 to 8116), by the most holes
open at once in Acts II, III and IV:

| None | 4, 5, 6 (first drawing) | 3, 3, 4 | 2, 3, 3 (two new a link) |
|---|---|---|---|
| 37 wins | 15 | 15 | 25 |

The goal is about 27. The holes themselves hardly ever hit: 6 times in 40
fights, against 368 other hits. What they take is the room his bullets need.
With 2, 3, 3 and two new holes a link, each closed after one link, so now only
one is replaced at a time and they stay.

## Tests

- 60 ticks of warning before any damage; damage only inside the round shape
- never more than the limit; the oldest closes first
- with all 12 spots taken, every free cell can still be reached
- no hole during the omen, over a lantern, or left after an act change or his
  death; the floor and the door colours are exactly restored
- holes are back after the Pack and the Compass
- no more sprites than before, and no slower frames

Picture: `~/projects/quintra-artifacts/lane5/1907/spec.png`, a mock-up over real frames.
