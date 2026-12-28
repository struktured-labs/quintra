# Duskharrow's black holes (#1907)

Status: **proposal, waiting for a yes. Nothing is built.**

## Why

From Act II on, Duskharrow can't be attacked for about 40% of the fight
(measured with the pilot, 9 fights, 3 heroes). Nearly all of that is the Soul
Link, when the HUD says NO ATK. It comes about every 280 frames. The floor has
nothing on it then, so the player only waits.

## What happens

1. The link's warning starts. **Two spots crack and pulse** for 60 ticks.
2. They open as **black holes**, 3x3 tiles, dark and turning.
3. They stay for 9 to 14 seconds, long after he can be attacked again. When
   the limit is reached, the oldest closes to make room.

| | Act I | Act II | Act III | Act IV | Easy |
|---|---|---|---|---|---|
| New holes a link | 0 | 2 | 2 | 2 | as Normal |
| Open at once, at most | 0 | 4 | 5 | 6 | 3 |

Act I has none, because he can always be attacked there.

## Rules

- **Warning:** 60 ticks (Easy 90), in the cracked look every boss's floor
  patches have. An average player reacts in 21 ticks, and the slowest hero
  walks out from the middle in about 15. That leaves 24 to spare.
- **Damage:** one heart on touch, and one more for every second the hero stays
  (Easy: half). It hits only inside the round shape, tested at the feet. The
  corners are free. A ward or a dodge-dash avoids it, as with other hits.
- **Where:** one spot is the free one nearest the hero, so standing still never
  works. The other is picked at random among those on screen.
- **Always a way through:** there are only 12 possible spots, in a 4 by 3 grid.
  The lanes between them are two or three tiles wide, and stay open even if
  every spot is taken.
- **Harvest:** every hole closes before the Harvest's omen, and none opens
  during it. The Doom Strike's safe squares have the floor to themselves.
- **Nightfall:** the four corner lanterns are never covered.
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

Today, of 80 fights: average 36 wins, skilled 69. The goal is about 27 average.
If it gets harder than that, the limits (4, 5, 6) come down first. The pilot
learns to see the cracks, after its reaction time, and the holes. Tuning uses
new seeds; seeds 7001 to 7016 are only for the final row on #1823.

## Tests

- 60 ticks of warning before any damage; damage only inside the round shape
- never more than the limit; the oldest closes first
- with all 12 spots taken, every free cell can still be reached
- no hole during the omen, over a lantern, or left after an act change or his
  death; the floor and the door colours are exactly restored
- holes are back after the Pack and the Compass
- no more sprites than before, and no slower frames

Picture: `~/projects/quintra-artifacts/lane5/1907/spec.png`, a mock-up over real frames.
