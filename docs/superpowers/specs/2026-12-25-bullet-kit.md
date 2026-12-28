# The bullet kit (#1766)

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
| pearl | 1 | a white ring and core, flashes gold in reach | 16x16 |

A small bullet's hitbox is 5x5, a big one's 14x14.

## Pattern calls (`bullet_kit.h`)

- `kit_ring`: a closed ring with a gap, or a fan. `KIT_PETAL` flies every
  other bullet at 3/4 speed (the petal burst).
- `kit_stream`: bullets over time from the caster. `turn` makes it a layered
  spiral, two `arms` with `KIT_WEAVE` a double helix, `KIT_AIMED` a needle
  line. The aim is taken once, at the first shot.
- `kit_shot`: one bullet. An orb or a carrier is the splitting burst.

## The pearl: batting a bullet back

Every hero can send a pearl home with a well-timed A, whatever the weapon.

- A press of A swings for 8 passes, then rests until 20 passes after the
  press. Holding A is one press, so it never bats; mashing often lands in the
  rest.
- The pearl goes back when its centre is within 14 px of the hero's on both
  axes (20 on Easy) during a swing. It flashes gold there.
- It then flies at the Colossus (or, with none, an enemy) at 3 px a frame
  and deals 10. That is past the 3-a-hit cap on a Colossus and does not
  count against its guard. It passes the Soul Link. A Boss Rush ward still
  stops it.
- A blade never cuts a pearl, so the timing is the same for every weapon. A
  raised shield still stops one. Thorn Mirror bats any pearl it reaches. Mirror Shard turns it with every
  other shot, as before.
- Mute stops it, as it stops attacks.

`bullet_bat.c` runs only while a pearl or its return is in the air
(`kit_pearls`). Art: OBJ tiles 0..7 of VRAM bank 1, loaded in boss arenas
only; the water ride owns them elsewhere and reloads them at every entry.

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

## The Sun Golem

`golem_volley` (golem_volley.c). The statue stands under the north wall, so its
heart throws fans down the arena, never rings; the fists hold most of the
sprites, so 8 to 15 bullets are out at once. Every bullet deals 1.

| Act | In turn |
|---|---|
| I | shards, 8 then 7 through their gaps · needles · a petal fan of stars |
| II | a petal fan of shards · stars · needles · a sun that bursts |
| III | needles · a hose of diamonds · shards · a sun (the lightest: grid, pillars and four fists) |
| IV | a petal fan of blades · needles · a carrier · stars |

- A beat waits until at most one fist is off its rest. The fists wait for
  nothing and are unchanged. None starts, and a hose stops, once a Solar
  Judgment or the giant fist is called for.
- `step * (count - 1)` is even wherever the hero should stand in a gap: `kit_ring`
  halves it in whole steps, so an odd one puts a bullet 11 degrees off, and
  `kit_aim` can add 11 more. Lopsided fans cost the skilled tier 17 -> 2 wins.
- Within 60 px of the heart it fires a wide fan of four instead: no gap of a
  full one is as wide as a hero there.
- The suns fly 45 degrees past the hero and burst beside them.
- The old ring hit for up to 3, so with bullets of 1 the average tier won 9 of
  40. `SG_PHASE_HP` went from 120 to 140 at each act change instead: 1 of 40,
  skilled 22, bot 21.

## Duskharrow

`kit_dusk_volley` takes turns between a stream and a petal burst led by a big
shot. Every bullet deals 1.
Every other petal burst is a pearl down an open lane at the hero, with ten
bullets closing the sides instead of a ring and the big shot below.

| Act | Stream | Petal burst | Led by |
|---|---|---|---|
| I | 3 needles in line | stars | a shard |
| II | 3 needles in line, faster | blades | a carrier |
| III | a double helix of diamonds | stars | an orb |
| IV | a layered spiral of stars | blades | a carrier |

## Briar Crown (step 2, `briar_volley.c`)

A swap: her aimed three-dart fan, corner ring and Last Bloom spirals now fly as
kit bullets. Needles are thorns, stars are rose petals. Every bullet deals 1.

| Act | Beats |
|---|---|
| I | 3 thorns; 6 petals; 3 thorns; 8 petals at two speeds |
| II | 5 crescents; 8 petals at two speeds; 3 thorns; 6 blades |
| III | a ring of petals; 3 thorns; a rosebud (orb) that bursts; 5 crescents; the Pollen Storm every third volley |
| IV | 8 blades at two speeds; 5 thorns; a carrier; a ring of petals; a ring of blades at each corner |

- **Her rests stay rests.** No volley from the lunge's tell to the end of the
  snag, winded, in the Last Bloom's walk or in the Doom's omen. As the crown
  opens, by whatever way, a flying rosebud or carrier, a corner's ring and a
  storm that has not fallen are called off, and one volley is skipped.
- A rosebud or carrier never flies while she coils (the lunge follows) or on
  the way to the Last Bloom: its burst would land there.
- The storm's grains are kit bolts, 2 px a tick as before: the old seeds took
  four OBJs of the shot budget each, and the petals starved them.
- Easy: the fans' lanes are a third wider, with two bullets fewer.
- No thorns at a hero within 56 px of the crown: that fan flies as petals. A
  needle crosses 47 px before an average player has seen it.
- `scripts/test_briar_volley.py` walks a hero through every curtain and checks
  the rests, the storm and the lanes.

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

## The Kiln King, Acts II to IV

Act I keeps its drills (2026-12-24-kilnback-drills.md). The later acts had
six-shot smoke rings and one twelve-shot wave, and Act IV had no bullets.

| Act | Curtain | Given up |
|---|---|---|
| II | a smoking chimney unrolls 13 stars round one gap beside the hero, then a fan of six shards with the hero on a gap | one of three volleys a chimney |
| III | at white heat a petal burst of blades; then each chimney weaves a double helix of diamonds | all smoke before the white heat (Easy: the second slag bomb too) |
| IV | an orb that bursts, then a fan of six and a fan of seven through its gaps | one of four falling bombs a cycle (Easy: three) |

- Choking the chimney cuts its stream. So does the Eruption's omen, and
  nothing fired before the omen bursts inside it.
- Easy fires fewer bullets with a wider gap. No fan is fired point-blank.
- `kiln_curtain.c` holds all of it; `kiln.c` says when.
- `scripts/test_kiln_curtain.py` walks a hero-sized box through every curtain
  and round the burning kiln.

`balance_arena.py`, stage 3 boss, Normal, 80 fights a tier, both builds with a
pilot that walks the open floor under the kiln:

| Tier | Before | Now |
|---|---|---|
| nonexpert | 1 | 0 |
| average | 15 | 11 |
| bot | 66 | 76 |

## The Unnamer (step 2, `finale_acts.c`)

Each cycle is a World Collapse, then the act's curtains. A cycle lasts as long
as before: with longer ones the hero ran to a corner less often and won more. On
Normal, below half health, it is 18 ticks longer: the charge stays 132 (#1872).
Every bullet deals 3, as the old shots did (`UB_BULLET`), and 1 in the Normal
campaign's full fight (`UB_BULLET_FULL`, #1872). A Rift Lance never comes out of
a rift within 56 px of the hero: a needle crosses that before anybody can move.

| Act | Curtains between Collapses |
|---|---|
| I | a helix: two woven arms of diamonds |
| II | a helix, and Rift Lances out of the anchors it left: a needle between two crescents |
| III | a spiral: two arms of stars; the Gravity Well: 12 of 16 stars on a ring, falling in |
| IV | Rift Lances, the Well, then a carrier and a petal burst of blades |

- The Collapse's blast throws a ring with its gap on the hero.
- No bullet is born while a Collapse charges.
- The Doom Strike's omen has none. The blast's ring goes up on its last tick.
- `scripts/test_unnamer_volley.py` checks all of it.

## Harkstone

One curtain on every guard landing, `HK_CURTAIN` (30) ticks after it, and
none on a breath landing: jump, curtain, weave, attack. Two kinds take turns.

| Act | One turn | The other |
|---|---|---|
| I | a ring of shards | five bolts at the hero |
| II | a petal ring of blades | a double helix of diamonds |
| III, the Choir | the same | the same, shorter |
| IV | the same | a layered spiral of bolts |

- A ring unfurls a bullet a tick (`bullet_unfurl.c`). Thirteen at once cost a
  half-second at 36 fps.
- In the Choir the wells sing in turn, so a curtain never tells which body is
  the stone.
- A stream ends before the next jump, so none leaves an empty well.
- The Echo and Act IV's shard ring use the kit too. The Choir's own fan is the
  Boss Rush's alone now. A Normal Boss Rush keeps its own volleys (#1642).
- `scripts/test_harkstone_curtain.py` checks all of it, and walks a hero-sized
  box through each curtain.

`balance_arena.py`, stage 1 boss, Normal, 40 fights a tier, both builds with a
pilot that keeps off the shut stone:

| Tier | Before | Now |
|---|---|---|
| nonexpert | 9 | 8 |
| average | 23 | 21 |
| skilled | 35 | 35 |
| bot | 36 of 37 | 35 |

## Bogheart

The heart fired no bullets before. Now it pumps a curtain out as its valve
shuts: thump, strike, then weave. Two kinds take turns. It came on every other
thump at first; since #1823 the campaign on Normal has one on every thump
(`2026-12-18-bogheart-overhaul.md` section 17).

| Act | One turn | The other |
|---|---|---|
| I | an unfurling fan of 9 diamonds | five bolts at the hero |
| II | 9 blades, a petal | an orb that splits into shards |
| III | 9 diamonds, a petal | a double helix of stars |
| IV | 9 blades, a petal | two sweeping arms of bolts |

- Fans open over the floor, east round by the south, and shift by half a gap
  from one to the next. The wall behind the heart gets none.
- Four rows of `bullet_curtain.c`'s table, and `curtain()` in `bogheart.c`.
- An act change, a Swallow and the kill stop them.
- `scripts/test_bogheart_curtain.py` checks it, and walks a hero-sized box
  through every spell without crossing the heart.

The curtain comes as the valve shuts because on the thump it burst in the face
of whoever stood under the open valve. No bullet does more than 1.

The shared pilot had two faults here, both fixed. It held its ward up against
curtains, and a live ward pauses Will. And it did not see spore marks.

`balance_arena.py`, stage 5 boss, Normal, 40 fights a tier, both builds with the
fixed pilot, `BOG_PHASE_HP` 120 (90 since #1823):

| Tier | Before | Now |
|---|---|---|
| nonexpert | 9 | 0 |
| average | 35 | 6 |
| skilled | 40 | 33 |
| bot | 40 | 33 |

Average and skilled "now" had 20 minutes a fight, the rest the usual 9. A
skilled win takes 7.2 minutes (median). At 40 HP a phase the nonexpert tier won 4.

## Shadow Keep

On Normal an enemy's shot brings a shard on each side of its line to the
hero, one pair a pass. Easy keeps single shots.

Ordinary monsters only: a body the room was built with, in a room that is no
mini-boss's or Colossus's. A Warden's volley is authored shot by shot, and a
wave, split or summoned body keeps its single shots. A shard flies 34 degrees
off the aim, so it never enters a gap the hero stands in.

## Rimeweaver

`wyrm_volley` (bank 60) fires from ticks 4 and 22 of an idle, and from tick 20
of a glide in Act III. A lunge's tell, an inhale and Absolute Zero's omen get no
new bullets.

A curtain is two wings centred 7 to 8 angles either side of the hero (one more on
Easy), four bullets each and then three. It unfurls a pair a pass from the open
middle outward. A whole ring from under the north wall wasted half its bullets.
All wear the icicles' frost, except on the white ice. Every bullet deals 1.
Except in Act III none are thrown at a hero within 44 px of the mouth, where
the wings would start on top of them.

| Act | First cycle | Second cycle |
|---|---|---|
| I | shards, then stars | stars, then shards and a needle |
| II | shards, then shards | blades, then blades |
| III | one snowflake of stars | the same |
| IV | blades, then shards and a needle | shards, then stars |

Speed set the count. Ten bullets made in one pass froze the fight for three
frames, and with 18 out a pass filled the whole frame, so the fight ran at half
speed until some had left.

Stage 4 boss, Normal, 80 fights a tier (16 seeds a hero), wins before and now:
nonexpert 0 and 0, average 21 and 7, skilled 33 and 28, bot 42 and 34.

What the tuning found: shots the hero must dodge cost the average and the
skilled tier alike (two a cycle: 0% and 17%). Wings that are safe to stand
between cost the average tier more. A second flake in Act III took the skilled
tier to 22%.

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

With pearls (same pilots, which bat them; 40 fights a tier): nonexpert 0 of 40
before and after, average 1 and 2, skilled 5 and 6, bot 27 and 23. None of
these differences is larger than the noise of 40 fights.

## The ordinary rooms (step 3)

This takes Shadow Keep's rule (step 1, above) to every stage.

Two sources, on Normal, for a room's own monsters only: never in a puzzle
room, a mini-boss's or Colossus's, from a wave, split or summoned body, or on
Easy. No bullet deals more than the shot it follows.

**Company** (`bullet_stage.c`): a monster's shot brings its stage's bullets,
two rows a stage, each on its own beat.

**The room volley** (`bullet_volley.c`): every few seconds one monster on
screen, whatever it is, sparks and ticks, and half a second later throws a
fan. Most monsters shoot rarely or never (main shows 0.5 to 3 shots on
average), so company alone could not fill a room. None in a room's first two
seconds or from a body within 40 px; each bullet deals half the body's
damage.

| Stage | Company | Volley | Every |
|---|---|---|---|
| 1 Crystal | a slow gem behind every 3rd aimed shot | 2 diamonds | 8.5 s |
| 2 Verdant | 2 stars, wide, every 2nd | 4 stars | 7.5 s |
| 3 Ember | 2 bolts every 2nd; a needle every 5th | 6 bolts, two speeds | 6.5 s |
| 4 Frost | 2 diamonds; a needle every 4th | 6 diamonds | 6.5 s |
| 5 Mire | 4 stars, two speeds, every 2nd; 2 diamonds every 4th | 6 stars, two speeds | 6 s |
| 6 Shadow | 2 shards (step 1); a needle every 3rd | 6 shards | 5 s |
| 7 Golden | 2 bolts; 6 stars every 4th | 10 stars | 5 s |
| 8 Bloodmoon | 2 blades; 4 shards, two speeds, every 3rd | 8 blades, two speeds | 4.5 s |
| 9 Void | 2 shards; 6 diamonds, two speeds, every 3rd | 14 shards, two speeds | 4 s |

**Fair.** Neighbours in a curtain fly at least 20 degrees apart. The fans have
an even count, so the lane is on the hero or right beside them; a closed ring
with `kit_ring`'s gap left 50 to 80 degrees there and nobody had to move. A
lone bullet flies down the hero's line only behind a shot that was itself going
to pass within 14 px, so never down the gap of a monster's own ring.

`scripts/test_bullet_rooms.py` reads both tables and checks all of this on the
cart. A room with a Basilisk's art in shows none of it (the tiles are taken).

## Cost

Frames a loop pass with N live shots, straight shots before and kit bullets
now:

| N | Stage 6, before | Stage 6, kit | Stage 5, before | Stage 5, kit |
|---|---|---|---|---|
| 8 | 1.01 | 1.00 | 1.03 | 1.01 |
| 16 | 1.18 | 1.01 | 1.33 | 1.12 |
| 24 | 1.40 | 1.12 | 1.67 | 1.39 |
