# Sun Golem overhaul: Solar Judgment (Boss 7/9, #1583)

Status: **design**. Parent #1444 (boss depth), boss bar v2 #1576 (spec
`2026-12-19-boss-bar-v2.md`, section 7). Builds on the shared Doom Strike
and arena tile systems (`boss_doom.c`, `boss_floor.c`, #1577) and on the
huge Golem body (#1306, `2026-12-15-huge-golem.md`). Stacked on Duskharrow
(#1615), which touches the same `boss_phase.c` and `golem_huge.c` hooks.

The audit's verdict: one of the two biggest gaps. The fight has 3 phases,
no minions, no floor change and no doom.

Since #1742 the fists grow in number by act and fuse in Act IV:
`2026-12-24-sun-golem-fists.md`.

## What stays

- **The body:** an 8x8-tile BG torso (64x64 px) on the arena's north wall,
  columns 10..17, rows 1..8, with the sun-heart core entity pinned inside it,
  plus two 16x16 OBJ fists. The torso is a wall to the hero while the Golem
  lives (`GOLEM_STATUE_STANDS`), and its wreck after (#1443).
- **The fists:** rest, track over the hero (the last 12 ticks hold still: the
  tell), drop, land, return; the sweep along the hero's row from phase 2.
  Contact hurts when just landed or sliding. #1874: not on the way down, and a
  sweep first holds still, trembling, at the screen's edge on the hero's row
  for 40 ticks (Easy 60).
- **Sunfall:** the signature's blast at an announced ground point, 24 px either
  way (36 until #1908: wider than the strip beside his body), 72 ticks after its
  first mark.
- **The glow:** the sun-heart and eyes pulse (palette 6).

## Acts

The fight moves from three phases (full, half, quarter) to four acts at
75 / 50 / 25% (`FOUR_ACTS` adds `GOLEM_SKIN`, `x_frac = act + 1`), with phase
HP at each change, like the other overhauled Colossi.

| Act | HP | New in this act | Mood |
|---|---|---|---|
| I, The Statue | 100-75% | Today's opening: fist slams, the volley | a temple, waking |
| II, The Idols | 75-50% | Sun Idols push out of the wall sockets; sweeps begin; Sunfall meteors; **one Solar Judgment** | the temple defends itself |
| III, The Grid | 50-25% | The Solar Grid; temple pillars fall and stay as cover; **one Solar Judgment** | the floor burns in squares |
| IV, The Walk | 25-0% | The torso cracks and **the Golem walks**; faster fists; idols return; **two Solar Judgments** | the stunner |

## Doom Strike: Solar Judgment

Built on `boss_doom.c`: one look and one sound, as every doom strike has.

1. **The rise (omen, 180 ticks; Easy x1.4).** Both fists leave their slams and
   rise high (`GH_FH` 40) over two marks: one on the hero's half of the
   arena, one on the other half, at least 6 tiles apart. Under each raised
   fist its **shadow** is a 4x3-tile rectangle: the doom's two safe
   rectangles (`boss_doom_safe`), painted the calm blue. The floor turns
   amber in three steps (the shared look), the HUD shows DOOM, every
   shot clears, idols and meteors pause. The sun-heart burns white.
2. **The strike.** Meteors fall on every cell but the shadows: the shared
   white flash and shake, the hit (one heart left, or the fall on one heart;
   Easy never kills; a held ward makes it an ordinary 2; a dodge-dash's
   i-frames carry the hero through).
3. **The recovery (60 ticks).** The fists slam down onto their shadows (the
   shadows are safe only until then: a slow, telegraphed drop), and the
   torso's heart lies open: every hit lands double, as Duskharrow's does.

**Second answer: strike the fists.** During the omen each raised fist takes
hits (a 16x16 box at its raised pose). Two hits on each fist (Easy: one)
drop both fists early: the omen ends at once with a **half strike**. A hero
outside the shadows takes an ordinary 2-damage hit, not the doom. The
recovery follows as usual.

**Reachability.** Each mark is chosen so that from anywhere in the arena
the nearer shadow is reachable at base speed within 120 of the 180 ticks
(tested over a grid of hero poses, as the Duskharrow lantern path is).

**Frequency.** As the shared rule says: once in Acts II and III, twice in
Act IV, never within 1200 ticks of the last, and never in Act I.

## Arena tile attacks

### Sunfall meteors (`BF_COMET`, Act II on)

Every 300 ticks (Act IV: 200) a meteor's shadow grows on a 2x2 cell near
the hero's trail (where they stood 1.5 s before, never under their feet
now): 48 ticks of warning, then the impact (2) and rubble (1) for 120
ticks. At most two at once. They pause during an omen.

### The Solar Grid (Act III on)

Ported from PR #1130's rush-only grid into the campaign fight, drawn with
BG tiles by the Golem's own painter: a 28x17 checkerboard of 4x4-tile blocks
is more than `boss_floor`'s four patches. Every 360 ticks (Act IV: 280):

- **Warn**, 60 ticks (Easy 90): one parity of blocks shows cracked, sunlit
  tiles.
- **Burn**, 40 ticks: those blocks burn. Feet in a burning block take 2 and
  are stumbled out (the `BF_LAVA` rule).
- In Act IV a flipped second grid follows straight on, so the hero steps
  across once and then back.

Cells come back from `room_floor_cell`, a dozen a tick, as the doom's are.
The torso's columns, the shadows of an omen and the door rows are never
part of the grid. State: the Golem's own scratch (the shared `gh_glow`
clock and new bytes in `SCRATCH_GOLEM`), never the `boss_overlay` FLOOR
guest that the meteors use.

### Temple pillars (Act III on)

When Act III begins, two pillars fall from the ceiling (a `BF_COMET`
warning, then the impact) at fixed spots left and right of centre. They
stay as **cover**: a 2x2-tile pillar stops hostile shots (the volley, idol
beams), and it is a wall to the hero (#1741; until then the hero walked
through it). The hero's own shots pass. A Solar Grid never burns under a
pillar, and no meteor falls on one. They crumble with the wreck.

- **Collision is a box, not tiles**, like the statue's (`sun_pillar_blocks`,
  asked by `room_step.c` and `room_collision.c` only while the statue stands).
  The tilemap and procgen parity are untouched, and nothing can be left behind.
  The box is the feet box every wall uses, so the hero can stand in front.
- **A pillar that lands on the hero** puts them beside it, nearest clear side
  first. The impact is the hit; the shove adds none.
- The walkway below the pillars stays open, and every floor cell still reaches a
  shadow of every Judgment layout.

## Minions: Sun Idols (Acts II and IV)

Two wall sockets, one on each side wall, glow (the `BF_WALL` warning, 40
ticks), then push out a **Sun Idol**: a 16x16 turret that stands in the
socket and fires one slow beam (speed 1) at the hero every 150 ticks.
6 HP (Easy 4). At most two alive. A broken idol leaves its socket dark
until the next act. They clear at the start of an omen and return after
it if their act still holds them.

They give the hero a choice: break the turrets (two quick kills, each a
small heal drop) or keep on the heart and take the crossfire.

## AOE

Sunfall (the signature), the meteors, the Solar Grid and the fists' sweep.

## Ways to win

- **Heart damage:** the sun-heart is the only weak point, as today; the
  recovery after each Solar Judgment opens it for double damage.
- **The fists answer:** striking both raised fists in an omen turns it into
  a half strike and still opens the heart.
- **Cover play:** in Act III the pillars block the volley and idol beams.

## Telegraphs

| Attack | Tell | Ticks |
|---|---|---|
| Fist slam | hovers over the hero, holds still | 40 |
| Sweep | drops at the screen's edge on the hero's row, roar, trembles in place | 40 (Easy 60) |
| Meteor | growing shadow | 48 |
| Solar Grid | cracked sunlit blocks | 60 (Easy 90) |
| Sun Idol | socket glows | 40 |
| Solar Judgment | fists rise, DOOM, amber floor, shadows painted blue | 180 (Easy 252) |
| The walk | torso cracks, rumble | 60 |

## The stunner: The Walk (Act IV)

At 25% the torso **cracks**: crack tiles stamp over its face, the eyes burn
red, and a rumble shakes the room for 60 ticks. Then **the Golem walks.**
Every 120 ticks it steps one tile toward the hero's column, up to 4 tiles
either way of its plinth (columns 6..21). Each step repaints the torso: the
floor comes back under the column it leaves (`room_floor_cell`), and the
column it enters is drawn over eight ticks, a row a tick. The core moves
with it. The wall box moves with it, and a hero standing where the next
column lands is pushed out first. The fists rest beside it wherever it
stands.

## The wreck

The existing wreck (#1443), drawn where the Golem stopped: the box the
last stamp recorded. The pillars crumble to rubble that clears on the next
room draw. The grid, meteors and idols clear at the kill, and the floor
comes back.

## Art (sprite-eval pipeline, gpt-image-2.6-sunburst, under $6, $0 Gemini)

Cute over accurate, the stage's gold and sandstone palette:

- **Sun Idol:** a 16x16 OBJ turret, one frame plus a firing frame (a sun
  mask on a short plinth).
- **Temple pillar:** a 16x16 BG piece (2x2 tiles), sandstone with a sun
  carving.
- **Cracks:** 4-6 BG overlay tiles stamped over the torso's face in Act IV.

The meteors, the grid's sunlit tiles and the fist shadows use the dungeon
set and the shared floor palettes (no new art). Winners go to the lane
artifacts; the repo keeps the quantized results and their generator script.

## Baseline (before the overhaul)

`balance_arena`, stage 7, 4 seeds a hero, on the Duskharrow head
(13cde6443). The Golem has 230 HP.

| Tier | Wins | Median win | Losses |
|---|---|---|---|
| Average | 5/20 (25%): Wolfkin 4/4, Vespine 1/4 | 0.7 min | 0.2-0.7 min |
| Skilled | 14/20 (70%) | 0.6 min | |

A 40-second sprint either way: the overhaul has to make it last 3-8 minutes
for the winners while taking the win rate down to 0-10%, which the length
rule (#1444) says to do with phase HP and windows, not more damage.

## Numbers to tune (playtest)

`balance_arena` stage 7, average and skilled tiers. Targets: an average
first-try win rate of 0-10%, a median average-tier win of 3-8 minutes, no
unavoidable damage, and the spread checked per kit (#1619: the pilot only
wards as Sauran and Picsean).

- Normal HP, and phase HP an act (GOLEM_PHASE_HP).
- Solar Judgment omen 180, safe shadow 4x3, fist hits to drop (2).
- Meteor cadence 300/200, grid cadence 360/280, warn 60.
- Idol HP 6, beam cadence 150, beam speed 1.
- Walk: a step every 120 ticks, 4 tiles either way.

## Tests

`scripts/test_sun_golem.py` (PyBoy, in the suite, the Makefile and CI):

- Four acts and the phase HP; the minimum HP never falls through an act.
- Solar Judgment: the omen's amber floor and blue shadows under the raised
  fists; struck to one heart outside, spared in a shadow; Easy never kills;
  both fists struck: the half strike (2 damage) and the open heart; the
  shadows are reachable from a grid of poses within the window.
- Meteors: the warning, the impact and rubble damage, never under the
  hero's feet at placement.
- Solar Grid: the warned parity burns, the other does not; the floor comes
  back exactly (`room_floor_cell`); no grid under a pillar or the torso.
- Pillars stop a hostile shot and not the hero's; they stop the hero on all four
  sides and in a dash, put a hero they land on beside them, are never painted
  over by a meteor, survive a Pack redraw, and leave nothing solid at the kill.
- Sun Idols: at most two, beams, killable, gone in an omen.
- The walk: the torso moves a tile, the floor comes back behind it, the
  wall box and core follow, and a hero in the way is pushed out.
- The kill: the wreck where it stopped; no grid, rubble, idol or meteor
  left; a Pack redraw keeps it so.
- Re-pinned shared tests for the four-act Golem.

## Playtest (as built)

`balance_arena --stages 7 --kinds boss`, 8 seeds a hero, Normal:

| Tier | Wins | Median win | Winning heroes |
|---|---|---|---|
| Average | 4/40 (10%) | 3.8 min | Wolfkin 3/8, Sauran 1/8 |
| Skilled | 7/40 (18%) | 3.6 min | Wolfkin, Sauran, Picsean, Vespine |

Losses run 1.5-4 minutes and most reach Acts III-IV. Corvin won no slice at
either tier, and Picsean and Vespine none at the average tier; that spread
is a follow-up (as #1619 is for Duskharrow), not a reason to hold.

How it got there. The first build was the baseline's sprint again (wins in
about 1 minute). The length came from windows, not hero damage (#1444):

- **The heart's stone:** outside the open window the sun-heart takes a
  share of a hit, the remainder carried (`sun_dealt`, `SS_CARRY`); open, it
  takes double. The share is a third for Wolfkin and a quarter for the others
  on Normal, a third on Easy (`SG_SHARE`, #1908; a third for all and the whole
  hit before). Boss Rush and the descent take it whole.
- **Phase HP 120** an act (was 40 in the plan).

**#1823, December 27.** With the safe place beside his body gone (#1879) and a
pilot that reacts like a person, nobody won. What killed was the slam: 70% of
the health lost, and no time to dodge it. So his slam warns for 40 ticks, his
shut body costs half a heart, and Normal has its own share per hero: Sauran
150%, Wolfkin 60%, Corvin 85% of 3/4, Picsean and Vespine no extra cut
(`fight_relief.c`, `SUN_NORMAL`). Easy and Boss Rush keep their shares. 200
arena fights: average tier 18 of 100, skilled 55 of 100, every hero winning
skilled, median win 4.3 minutes.

The pressure on the hero came down so a fight can last that long:

- each volley pause stretched twice by `SG_VOLLEY_SLACK` (240; Act IV 150);
- fist rests 170 / 130 / 100 (Act I / II-III / IV; were 90 / 70 / 50);
- **the fist tell is 40 frames, was 24, and 12 first** (`SG_FIST_TELL`): a hero
  at 1 px a frame needs about 12 frames to leave the fist's box, and an average
  player 21 to react. At 24 nobody could dodge it on sight (#1823);
- meteors 420 / 300 ticks and **only in Acts II and IV** (the grid has the
  floor in Act III); grid 480 / 360; idol beams every 210.

## Deviations from the plan

- The idols' warning is a blink of the OBJ, not a `BF_WALL` patch.
- The torso redraws whole at once on a step (no column wipe).
- Meteors skip Act III (above).
- The pilot learned the fight as a player reads it
  (`quintra_pyboy_env.py`, `run_pyboy_checkpoints.py`): the Judgment's
  shadows through the Doom Strike observation Duskharrow's Harvest uses,
  the Solar Grid's warned squares (`grid_guard`), the fists' tell, slam,
  landing and sweep as hazard boxes, and the Golem's floor patches. Before
  that it read none of them and stood in the strike. The floor patches are
  read in this fight only: the other Colossi's pools were tuned on a pilot
  blind to them.

## Review fixes (independent review before the PR)

- The shot box follows the walk (`large_boss.c`): it stayed on the plinth,
  so shots hit empty floor and missed the walked torso.
- The grid's stumble goes back to a pose the hero stood in, and only if it
  is clear (it could pin the hero in the torso or a wall).
- On Easy the pillars wait out the 1.5x warning before they are drawn.
- Meteors never mark the torso or the column a step takes, and the walk
  never steps onto a patch (`boss_floor_in_column`), so no stamp punches
  floor into the statue.
- The wreck's empty cells read `room_floor_cell` (a walked box can end past
  `ROOM_W`).
- `grid_paint` divides once a pass; `sun_fall` frees the FLOOR guest.
