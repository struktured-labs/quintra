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
| New holes a link | 0 | 2, then 1 | 2, 2, then 1 | 2, 2, then 1 | 2, then 1 |
| Open at once, at most | 0 | 3 | 4 | 4 | 2 |

Act I has none, because he can always be attacked there.

## Rules

- **Warning:** 60 ticks (Easy 90), in the cracked look every boss's floor
  patches have. An average player reacts in 21 ticks, and the slowest hero
  walks out from the middle in about 15. That leaves 24 to spare.
- **Touch (#1967):** two hearts (Easy one), without the stage's usual relief.
  Who has two hearts or less keeps half a heart; the next touch kills. The hole
  then spits the hero out, 32 px in 8 ticks, to the side with the most room, and
  closes. It hits only inside the round shape, tested at the feet. A ward or a
  dodge-dash avoids it, as with other hits.
- **Pull (#1967):** within 28 px of its middle, two tiles past the rim, an open
  hole draws the hero in by a quarter of their own walk, within 20 px by not
  quite half. Only the nearest hole pulls, so walking straight away always gets
  out, slowed or not. None from a crack, in a dash, held by Stop, or in the
  i-frames after a hit. Dust streams in on the floor along four arms.
- **Where:** of a pair, one is the free spot nearest the hero, and one is random
  among those on screen. Single holes take turns. **Never within a step of the
  hero** (23 px): a crack they walk onto waits until they are off it.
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

Average pilot, wins of 80 on seeds 8101 to 8116. The goal is about one in three.

| | Wins |
|---|---|
| No holes | 37 |
| 4, 5, 6 as first drawn | 15 |
| 1, 2, 2 as shipped in #1948 | 27, later 26 |
| 3, 4, 5 with nothing opening near the hero (#1967) | 25 |
| 3, 4, 4, pull at a third and five eighths of a walk, two hearts | 3 |
| the same, volleys at a fifth of their beat | 6 |
| pull at a quarter and not quite half, volleys at half | 9 |
| **and 50 health an act, not 80, volleys at a fifth: as built** | **22** |

Without the pull the holes hardly ever hit; they only took the room to dodge in.
With it an average pilot is bitten about every other minute, so his bullets alone
could not pay it back. While three or more holes are open 200 of 256 ticks of his
volley pause do not count.

The pilot leans against the pull as a person does who sees the dust: it looks 12
frames ahead along its way, pull included. Without that it was drawn in while
shooting and won 0 of 80.

## Tests

- 60 ticks of warning before any damage; damage only inside the round shape
- never more than the limit, and that many really open and drawn; the oldest closes first
- the pull and the ways out of it: `test_dusk_pull.py`
- with all 12 spots taken, every free cell can still be reached
- no hole during the omen, over a lantern, or left after an act change or his
  death; the floor and the door colours are exactly restored
- holes are back after the Pack and the Compass
- no more sprites than before, and no slower frames

Picture: `~/projects/quintra-artifacts/lane5/1907/spec.png`, a mock-up over real frames.
