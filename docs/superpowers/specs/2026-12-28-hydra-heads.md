# Blood Hydra: three heads, three attacks (#1909)

Picture, from mGBA: `evidence/fixes/hydra-heads-1909.png`.
Code: `src/game/hydra_heads.c` (bank 71), the volley beats in
`hydra_volley.c`, bites and drawing in `hydra_huge.c`.

## The heads

A head wears the colours of what it shoots, so its colour is its warning.

| Head | Look | Attack |
|---|---|---|
| **Lance** (left, amber) | horns, long snout | Three fast needles, 8 ticks apart, along one line, fixed as its jaw opens |
| **Bloom** (middle, magenta) | petal frill | One slow orb that bursts into a ring of shards |
| **Tusk** (right, white) | heavy jaw, tusks | One pearl the hero can bat back |

An attack is 32 ticks of warning (Easy 48) with the jaw open and the head
rearing up to the coil, then the shots, then the head hangs open for 40 ticks.

A head still withers at Acts II and III. **Its stump keeps the attack**, with a
16x16 glow for a warning: a star for the Lance, a disc for the Tusk.

A batted pearl gets home through scales and coil, lands for its 10
(`kit_bat_home`), and throws every living head open for 60 ticks.

| Act | Beats |
|---|---|
| I | Lance, Lance (furious: a fan of 8), Bloom, Tusk |
| II | Bloom, the Lance stump through the orb, Lance (a fan of 8), two pearls |
| III | Two orbs, lances, Lance (the heart's hose), a pearl |
| IV | Five lances at once, a pearl, an orb that shoots; a rest; Lance (a petal fan) |

Easy, Boss Rush and the descent get no stronger forms (two pearls, two orbs, the
five-lance fan, the orb that shoots) and at least 110 ticks a beat.

## Fury: the answer to greed

Normal campaign only. **Ten hits on him without losing health make him furious**
for 15 seconds at least, and then until the hero loses some. His hide glows.

- The heart's fans and its hose belong to the fury, each fan with a second wave
  through the gaps of the first. Outside it the Lance has those beats.
- The Lance shoots a second volley, aimed anew, and answers every other beat.
- The Bloom's orb leaves a second ring in the first one's gap.
- Beats take half the time and Blood Rain comes every 120 ticks.
- He hardly rests between bites, and bites and attacks no longer take turns. A
  head whose attack is next holds its bite.
- After five hits he snaps every scale shut for 90 ticks. A batted pearl throws
  them open again.

From five clean hits on, the Lance also answers a batted pearl.

## What he gave up

- Bites and attacks take turns: neither starts while the other is marked.
- Outside a fury a head rests 250 ticks between bites, 130 in Act IV (was 100
  and 36), and its scales stay shut until it stops over the hero. Two
  thirds of his health used to go while a head was biting, so this is also what
  makes the fight longer.
- The shared three-way spit is gone, and the heart fires one beat in four.
- Wall vents only in Act IV (and in a fury in Act III), Blood Rain half as often,
  and none while a pearl is out.
- A bite or a touch costs half a heart on Normal, as at Briar Crown and the Kiln
  King (was a whole one, and under no hero's share).
- The hero's share of every hit on Normal (`HYDRA_NORMAL`) is lower: there are
  twice as many attacks, and each costs less.
- A bitten head stays stuck for 36 ticks, 24 in Act IV (was 48 and 32): the
  other openings came on top.

His health and the refill at each act are as before.

**Changed from the proposal:** a head may shoot from 24 px, not 40. The 40 was for
a spit without a warning. After 32 ticks of warning a lance from 24 px lands on
tick 42; an average reaction and the slowest hero's step need 36. At 40 the
heads skipped most attacks on anyone who fought them up close.

## For colour-blind players

`evidence/fixes/hydra-heads-colour-blind-1909.png`. Distance of the Bloom from
his red (CIELAB, about 25 is easy to tell apart): 79 in normal sight, 75
red-blind, 73 green-blind, 37 blue-blind. Lance and Tusk come close together for
a blue-blind player, so the two glows differ in shape too.

## Budget

His state, 26 bytes, lies in the shared boss block on Bogheart's bytes: the two
are never in one arena, and `check_boss_overlay.py` allows exactly that pair.

28 sprite tiles, bank 1, 40 to 67 (9 before); no new palettes; heads and necks as
before, a stump 2 sprites, 5 while it warns. At most 40 sprites and 10 a line.
