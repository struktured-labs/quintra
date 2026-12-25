# The bullet kit (#1766, step 1)

One set of bullets and pattern calls for every boss, so a fight's shots can
differ by shape, size, speed and path instead of by count. Step 1 builds the
kit and shows it on Duskharrow and in Shadow Keep's ordinary rooms. Moving the
other bosses and stages over is steps 2 and 3.

## Styles

| Style | Speed (px a frame) | Look | Size |
|---|---|---|---|
| needle | 2.25 | points along its path | small |
| bolt | 2 | crackles, 2 frames | small |
| shard | 1.5 | crescent, points along its path | small |
| blade | 1.5 | turns, 4 frames | small |
| diamond | 1.25 | pulses, 2 frames | small |
| star | 1 | spins, 2 frames | small |
| orb | 0.6 | flashes, then bursts into shards | 16x16 |
| carrier | 0.6 | fires aimed needles on the way, then bursts into a ring of stars | 16x16 |

A small bullet's hitbox is 5x5, a big one's 14x14.

## Pattern calls (`bullet_kit.h`)

- `kit_ring`: a closed ring with a gap, or a fan. `KIT_PETAL` flies every
  other bullet at 3/4 speed (the petal burst).
- `kit_stream`: bullets over time from the caster. `turn` makes it a layered
  spiral, two `arms` with `KIT_WEAVE` a double helix, `KIT_AIMED` a needle
  line. The aim is taken once, at the first shot.
- `kit_shot`: one bullet. An orb or a carrier is the splitting burst.

## Where a bullet lives

A kit bullet is an ordinary `ENT_PROJECTILE` with `EF_BOSS_PROJECTILE`, so
the wards, Thorn Mirror, Aegis, Soul Link and status code treat it like any
boss shot. What differs:

| Field | Use |
|---|---|
| vx, vy | whole part of the 8.8 velocity |
| x_pad, y_pad | its fraction |
| state | style |
| state_timer | life; an orb or carrier bursts at 0 |
| ai_data[0] | angle, 32 a turn, 0 north, clockwise |
| ai_data[1], [2], [7] | 3, 0 and the pass count: "a boss spiral that has had its turn" |
| ai_data[6] | 0xD1, the kit's marker |

`entity_update.c` already skips a boss spiral that has had its turn, so the
shared per-bullet path has no new check. `kit_tick` runs once a pass, before
the first shot, and moves every kit bullet in one assembly loop.

## Budgets

- 18 hostile shots at once on Normal, 12 on Easy; 6 entity slots always free.
- Art: OBJ tiles 23..25 and 30..39 of VRAM bank 1, loaded once a room. Tiles
  26..29 are the caster effects'. The big two use the boss atlas's tiles
  210..213. The kit stays off while a Basilisk's art is in.
- Rooms up to 248 px a side only.
- Every ring leaves a gap a hero can walk through, wider on Easy.
  `scripts/test_bullet_kit.py` records every volley of the four acts and
  walks a hero-sized box through it, 2 px clear on Normal and 4 on Easy.

## Duskharrow

`kit_dusk_volley` takes turns between a stream and a petal burst led by a big
shot. Every bullet deals 1.

| Act | Stream | Petal burst | Led by |
|---|---|---|---|
| I | 3 needles in line | stars | a shard |
| II | 3 needles in line, faster | blades | a carrier |
| III | a double helix of diamonds | stars | an orb |
| IV | a layered spiral of stars | blades | a carrier |

## Blood Hydra (step 2, `hydra_volley.c`)

The coil lies under the north wall, so the heart throws fans down the arena,
never rings. A fan goes out in two staggered waves, the second through the
first one's gaps. Every bullet deals 1.

| Act | Heads | Beats |
|---|---|---|
| I | 3 | each head spits a bolt; a fan of shards; bolts; a fan of stars |
| II | 2 | bolts; two staggered waves of diamonds; a fan of shards |
| III | 1 | a hose of shards swings from side to side; an orb; two waves of stars |
| IV | 1 | two waves of blades, the first a petal burst; a carrier; a hose of stars |

- A head within 40 px of the hero does not spit.
- The heads and necks take 21 OBJ in Act I, so it has the fewest bullets.
- Bloodtide's omen has none, and cuts a running hose.
- `scripts/test_hydra_volley.py` walks a hero through every curtain.

## Shadow Keep

On Normal an enemy's shot brings a shard on each side of its line to the
hero, one pair a pass. Easy keeps single shots.

Ordinary monsters only: a body the room was built with, in a room that is no
mini-boss's or Colossus's. A Warden's volley is authored shot by shot, and a
wave, split or summoned body keeps its single shots. A shard flies 34 degrees
off the aim, so it never enters a gap the hero stands in.

## Balance

`balance_arena.py`, stage 6 boss, Normal, 8 seeds a hero (40 fights a tier):

| Tier | Wins before | Wins now | Hits a minute before / now |
|---|---|---|---|
| nonexpert | 2 | 0 | 5.6 / 6.4 |
| average | 7 (17%) | 1 (2.5%) | 5.4 / 5.6 |
| skilled | 8 (20%) | 6 (15%) | 4.6 / 4.6 |
| bot | 9 (22%) | 23 (57%) | 3.2 / 1.9 |

What the tuning found: needles that re-aimed at every shot landed 57% of all
hits, because no sidestep beats them. The stream now takes its aim once.

A 9,000-frame walk through Shadow Keep (average tier, 15 walks) takes 5.4
hits a minute; it took 5.5 before the shards.

## Cost

Frames a loop pass with N live shots, straight shots before and kit bullets
now:

| N | Stage 6, before | Stage 6, kit | Stage 5, before | Stage 5, kit |
|---|---|---|---|---|
| 8 | 1.01 | 1.00 | 1.03 | 1.01 |
| 16 | 1.18 | 1.01 | 1.33 | 1.12 |
| 24 | 1.40 | 1.12 | 1.67 | 1.39 |
