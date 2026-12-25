# Kilnback drills: Act I of the Kiln King (#1752, #1753)

Act I is the pack of five Kilnbacks. Playtest: the shots felt scattered,
a Kilnback fell to one shot, touching one cost little, and the pack never
worked together.

## Aimed fire (#1752)

The old shots went along the nearest of eight directions (most passed the
hero by), and the Wheel fired outward in opposite pairs. Now, in every loose
formation, the Kilnbacks take turns. One rattles and glows for 14 frames,
then fires one shot along the nearest of 32 angles to the hero. It does not
lead him: a step aside always works. A body within 32 px skips its turn.
Normal shots move at speed 2, Easy at 1. The Press keeps one volley of
upward lanes.

## Drills (#1753)

A drill follows each loose formation (Wheel, wall, Press, pincer, Brandwalk,
chain, Broken). It fires nothing: the bodies are the attack. Frames 120 to
183 are the usual peel and open vent.

| drill | what it does | tell (Normal / Easy) | the gap |
|---|---|---|---|
| Wall | a file crosses the arena over the hero | 28 / 40 frames of rattle | one 28 px gap, starting 7 px from his feet |
| Pincer | two files snap shut along his row | 28 / 40 frames | everything above and below that row |
| Chain | one after another dives down his column | 14 frames each | either side of the column |

Charges move 4 px a frame, 3 on Easy, and the fifth Kilnback sits out the
chain on Easy.

## Durability and contact (#1753)

Each hit takes at most a fifth of a Kilnback's band of the bar (a third on
Easy), so it takes at least five (three) hits. The boss's HP and the later
acts are unchanged. Contact with an attacking body costs 2
before the hero's soak instead of 1. It stays 1 for the fire pools, for a
body still walking to its place (the first 36 frames, before any tell) or
standing by from the peel on (frame 120, the close heroes' way in), on Easy, and in Boss Rush, which also uses Easy's three hits: fight 3 was
already the Rush's hardest early one.

## Measured (balance_arena, stage 3, 5 heroes)

| | tier | before | after |
|---|---|---|---|
| Normal | average | 17/60 wins, median 3.3 min | 8/80, 3.5 min |
| Normal | bot | 44/60, 4.4 min | 46/80, 4.2 min |
| Normal | nonexpert | 0/60 | 0/80 |
| Easy | average and nonexpert | 80/80, 0.7 min | 80/80, 1.2 to 1.3 min |
| Boss Rush fight 3 | average | 2/15 | 5/15 |

Scaled back on the way: with hard contact at all times, half of the average
fights ended in Act I (bodies walking to their places ran the hero over),
and the close heroes paid for walking to the vent. Wolfkin kept 90% of the
fight's damage share until #1766 gave up most of the bombs that hit him.
