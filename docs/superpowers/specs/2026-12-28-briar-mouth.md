# The Briar Crown's open mouth: the Thorn Wreath (#1968)

Status: built (approved as drawn, Dec 28). Pictures: the storyboard
`evidence/fixes/briar-mouth-1968-storyboard.png`, and the cart itself in each act
with colour-blind views, `evidence/fixes/briar-wreath-1968.png`.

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

Her ordinary volley goes on beside the wreath, but never on the tick a wreath
flies (the two at once cost a frame). That is what makes the open mouth the
wildest time: the wreath alone looked busy, but its standing thorns are
harmless and its flown ones leave fast, so on main's seeds it was still the
calmest stretch (3.7 bullets in the air open against main's 4.3).

As she shuts, a standing wreath wilts and the pattern's bullets go out. None
starts that could not fly before she shuts. The Last Bloom keeps its spirals.

Art: six new OBJ tiles (bank 1, 40-45), outlined thorns, petals and a blade,
made by `scripts/gen_briar_wreath.py` (`--check` runs in `make test`). Gold on
the green hedge, pale in Act III where the hedge flowers gold.

## Fair
- 30 ticks = 21 to see it + 9 to step. At a close hero's distance (28 px) thorns
  are about 21 px apart and a hero needs 11, so the nearest safe spot is at most
  6 px away. The pocket is the comfortable place, never the only one.
- Close heroes (Wolfkin, Sauran) strike while the wreath stands and in the pocket.
  Ranged heroes find the wreath wide open; the blades are aimed at them.
- 10 sprites a line: head 4, hero 2, two thorns, leaving 2 for a swing or blades.
- One hit stays half a heart. No flashes.

## Paid back
In this order, as the numbers asked:
1. Open, she skips one step in four (a ripe bud keeps its half pace), and she
   does not burst: her wreath stands where it was read.
2. Wolfkin's fire opens her for 65 ticks, not 40. A wreath needs more than 30
   ticks of opening left to start, so a 40-tick fire opening gave him the
   danger and none of the reward (0 of 8 average). 90 was too much (9 of 12).
3. Shut, her rain comes an eighth slower.

Measured on the same seeded fights, main 353f7e9ca against this branch
(`balance_arena.run_slice`, stage 2 boss, average tier seeds 901-914, 12 a hero;
skilled 901-903; Easy 901-902):

| | Main | Thorn Wreath |
|---|---|---|
| Average, won | 26 of 60 (43%) | 30 of 60 (50%) |
| per hero (of 12) | Wo 3, Sa 8, Co 6, Pi 6, Ve 3 | Wo 5, Sa 6, Co 8, Pi 8, Ve 3 |
| Skilled, won | 11 of 15 | 10 of 15, every hero at least once |
| Easy, won | | 10 of 10 |
| Win median (average) | 3.3 min | 2.9 to 3.1 min |
| Bullets in the air, open / shut | 4.3 / 7.0 | 5.5 / 6.3 |
| Bullets within 40 px of the hero, open / shut | 0.97 / 1.26 | 1.15 / 1.14 (911-914: 1.19 / 1.10) |
| HP lost a minute, open / shut | 1.6 / 2.6 | 2.4 / 2.8 |

The pilot dodges well enough that its HP still drops less open than shut; by
what is in the air and near the hero, the open mouth is now the busiest time.
Variants tried on the way: the wreath alone (calmer than main), with petals
between wreaths (Wolfkin and Vespine 0 of 8), full pace with her volley (12 of
40), half pace with her volley (fights of 1.3 to 1.9 min for Corvin).

## Tests
The pattern runs only while the mouth is open, in every act and by every way of
opening; the stand is 30 ticks and harmless; a hero-sized walk through each
round; the sprite line, bullet cap and frame time; the light Easy version.
`test_briar_volley.py`'s "rests" keep holding while she is shut.
