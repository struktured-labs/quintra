# The Briar Crown's open mouth: the Thorn Wreath (#1968)

Status: storyboard, waiting for a look. No code yet.
Picture: `evidence/fixes/briar-mouth-1968-storyboard.png` (a mock-up).

## Why it is calm today
Since #1766 the opening is a rest by design: `hush()` calls off what is on its
way and skips a volley. Measured on main (353f7e9ca, average tier, 6 fights a hero):

| | Open | Shut |
|---|---|---|
| Kit bullets in the air | 2.3 to 5.1 | 6.2 to 6.6 |
| HP lost a minute | 0.9 to 2.7 | 2.3 to 2.8 |

An opening lasts 125 to 245 ticks in the middle half (Wolfkin's median is 67,
since her fire opens it for 40), and in most the head wanders about 100 px.

## The Thorn Wreath
1. She opens as today: tell, chime, `hush()`. Buds sprout round her head.
2. A wreath of thorns stands round the head for 30 ticks and moves with it. Eight
   places, two empty side by side: the pocket. Standing thorns are harmless.
3. It flies: the thorns shoot straight out at needle speed and are gone.
4. A pause, then the next wreath, its pocket a quarter turn further.

| Act | Added |
|---|---|
| I | the wreath alone |
| II | two aimed blades between wreaths, after a 30-tick glint at the mouth |
| III | slow petals follow each wreath; pale bullets, since gold vanishes over the flowering hedge; no Pollen Storm starts while she is open |
| IV | shorter pauses, three blades, the pocket sometimes turns back |
| Easy | three places empty, longer pauses, no blades before Act III, no petals |

As she shuts, a standing wreath wilts and the pattern's bullets go out. None
starts that could not fly before she shuts. The Last Bloom keeps its spirals.

## Fair
- 30 ticks = 21 to see it + 9 to step. At a close hero's distance (28 px) thorns
  are about 21 px apart and a hero needs 11, so the nearest safe spot is at most
  6 px away. The pocket is the comfortable place, never the only one.
- Close heroes (Wolfkin, Sauran) strike while the wreath stands and in the pocket.
  Ranged heroes find the wreath wide open; the blades are aimed at them.
- 10 sprites a line: head 4, hero 2, two thorns, leaving 2 for a swing or blades.
- One hit stays half a heart. No flashes.

## Paid back
In this order, as far as the numbers ask: she moves at half pace while open; the
rain outside thins; Wolfkin's fire opening grows from 40 toward 90 ticks.

Goal: average near 35 of 80, skilled close to main, both measured on the same
seeds; more HP lost a minute open than shut.

## Tests
The pattern runs only while the mouth is open, in every act and by every way of
opening; the stand is 30 ticks and harmless; a hero-sized walk through each
round; the sprite line, bullet cap and frame time; the light Easy version.
`test_briar_volley.py`'s "rests" keep holding while she is shut.
