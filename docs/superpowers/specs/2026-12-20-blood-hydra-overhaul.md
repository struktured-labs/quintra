# Blood Hydra: the stage-8 Colossus, bar v2 (#1584)

Child of #1576 (boss bar v2, spec `2026-12-19-boss-bar-v2.md`, PR #1587),
under #1444. The huge Hydra (`2026-12-15-huge-hydra.md`, #1306) stays: a BG
coil under the north wall, three OBJ heads on OBJ necks, a pinned core that
owns HP, the bar, the acts and the volleys. This spec adds what bar v2 asks
of every Colossus and the Hydra lacks today: a gimmick that changes how the
fight is played, a Doom Strike, arena tile attacks, minions, and phase HP.

Template: Bogheart's retrofit (#1639, PR #1647). Its lesson is binding here:
adds that die in volume feed on-kill relics (Vampiric Sigil heals, Will XP),
so a minion cap is per act, not per alive count, and adds drop no hearts.

## 1. The bar

- Every bar-v2 piece, on the shared systems: `boss_doom.c` (Doom Strike) and
  `boss_floor.c` (tile attacks), so the doom's look, its one-heart rule, its
  Easy rule and the floor restore match the other Colossi.
- Targets (#1444, grokbot): average-tier first-try wins 0–10%, the median
  average-tier win 3.5–6+ min, more than one hero viable, no unavoidable
  damage. Length is tuned with phase HP and windows, never hero damage.

## 2. Today's fight, and what stays

- Four acts (boss_phase.c: 3/4, 1/2, 1/4). Act II withers the left head, Act
  III the right one, the middle head rages through Act IV.
- One head at a time aims, holds a 10-frame tell, lunges to where the hero
  stood, bites, draws back. No spot is out of every strike (#1367, #1391).
- Shots hurt the core only on a living head; the coil is armour (#1352).
- Volleys (`finale_acts.c`): Three Heads (one lane from each living head's
  mouth) and a four-arm curving cross that turns 45° each cast.
- No phase HP, no minions, no tile attacks, no doom.

All of that stays. The cross volley was named "Bloodtide" in code comments;
it is renamed **the blood cross**, and Bloodtide is the doom.

## 3. The gimmick: heads that wither under fire

Each head has its own small pool, `HY_HEAD_HP` (Easy half). A shot that hits
a living head still hurts the core as before, and also spends the head's
pool. A spent head **withers early**: it falls, its strike and its volley
lane are gone, and its stump keeps the fight changing (§5, §6).

- **At least one head always lives.** Shots on a head are the only way to
  hurt the core, so the last living head never withers; its pool stops at 1.
- **The schedule still holds.** Act II leaves at most two heads, Act III at
  most one: at an act change the scheduled head withers if it lives, else
  the leftmost living head that is not the last.
- **The choice.** Spreading fire keeps three heads striking and three lanes
  in each volley. Focusing one head thins the attacks sooner, but its stump
  pools blood and sprouts Hydralings. Withering a head inside a Bloodtide
  omen opens a second island (§4): that is the doom's answer.

## 4. Doom Strike: Bloodtide (`boss_doom.c`)

- **When:** once in each of Acts II, III and IV, `HY_DOOM_AFTER` ticks into
  the act with no head striking, never within `HY_DOOM_GAP` (1200 ticks,
  20 s) of the last.
- **Omen:** the shared 150 frames (Easy 210): the shared amber floor reads
  as blood flooding in, and the shared calm cells are the island. Every head
  draws back to its rest and holds; the volleys hold; blood pools, vents and
  Hydralings clear at its start. Nothing else hurts during the omen.
- **Safe cells:** one island, chosen when the omen starts from three
  candidates south of the heads' rests: south-west (2,11 5×4), south (11,12
  6×3) and south-east (21,11 5×4). The omen takes the farthest one within
  `HY_ISLE_REACH` (88 px, eight-way walk from the hero's feet), so the hero
  always has to move but never further than 3/4 of the omen at the slowest
  walk (SPD 4: 0.8 px a frame, 120 px over 150 frames). The test walks every
  feet cell (rows 2..15, cols 1..26, coil excluded); the worst is 72 px.
  - The bar-v2 design asked for an island that shrinks over the omen. The
    shared doom paints its safe rectangles once, so the island is fixed for
    the omen; it moves between omens instead, because the hero does.
- **The answer: wither a head during the omen.** Its stump opens a second
  island under it (`boss_doom_safe_now`, new in `boss_doom.c`: it appends the rectangle and restarts the paint job, keeping the pre-omen floor colours).
  A head can wither in the omen only if two or more live (§3).
- **The strike:** every live head bites the flood at once (the shared strike:
  one heart left, or the kill on one heart; Easy never kills).
- **Recover:** 60 ticks: the heads hang limp, open to fire.

## 5. Arena tile attacks (`boss_floor.c`)

- **Blood pools** (`BF_LAVA`) where a head withers: a patch under its stump,
  warned `BF_WARN_MIN`, live `HY_POOL_LIVE`, re-poured each time it dries
  while the stump stands. Restored exactly from `room_floor_cell`.
- **Wall vents** (`BF_WALL`), Acts III–IV: a warned run along the south
  wall that spits, the way out marked by its gap.
- Both stop at an omen's start, repaint after the Pack screen (the FLOOR
  guest), and leave nothing after the wreck.

## 6. Minions: Hydralings

A Rope (`ENEMY_ROPE`, the slither-then-charge snake), re-tinted to the
Bloodmoon red, sprouts beside a stump.

- **Two an act at most** (`HY_LINGS`), not two alive; never in an omen,
  cleared at its start; never within 32 px of the hero; Acts II–IV.
- The puzzle-spawn tag: a kill leaves a coin at most, never a heart.

## 7. HP, the window, pressure, Easy, pilot, tests

The stage-8 arena on main (67 HP) ended in 12 s: 37/40 average-tier wins,
before the Hydra could kill anyone. At 255 HP the same fight killed every
hero inside a minute. Tracing each hit (`tmp/hydra_trace.py`,
`tmp/hit_tally.py`) gave the changes below, each aimed at a measured source
of damage, none adding damage to the hero.

- **HP.** `HY_HP` 255 in the campaign (Easy `HY_EASY_HP_PCT` 30%), set in
  `colossus_body_spawn` after the stage's HP share; Boss Rush and the
  post-win descent keep theirs. **Phase HP** `HY_PHASE_HP` refills the core
  (capped at its maximum) at each act, Normal only: the length knob.
- **The window: closed scales.** An idle head is armoured; a shot on it is
  refused like a coil catch (spark, no damage). A head opens as it rises to
  aim and stays open through the tell, lunge, bite and draw back. Every
  living head is open through a Bloodtide (omen and recover), so the answer
  in §4 stays possible. Closing the aim's drift as well (open from the tell
  only) left the ranged kits too little time to land hits: 0-5/40 skilled
  wins at any phase HP. Damage with no shot box (B spells, splash, the
  Vortex, Will arts, the hookshot strike) asks `hydra_shut`, as it asks
  Harkstone, the Wyrm and Bogheart: shut while every living head idles,
  and when it lands it spends the first open head's pool.
- **A readable tell that marks the spot.** The tell was 10 frames, shorter
  than any reaction the balance model gives a person (15 skilled, 21
  average): bites were 15 of 21 traced hits. `HH_TELL` is 44 frames
  (`HH_TELL_RAGE` 32 in Act IV), and the strike's depth is read as the tell
  starts (`hy_depth`), so a step off the marked spot on either axis dodges.
  It still reaches the hero's row at the tell, so no spot is out of reach.
- **The punish window.** A head that has bitten stays in the ground,
  open and harmless (only the lunge and bite hurt), for `HH_STUCK` 48
  frames (`HH_STUCK_RAGE` 32 in Act IV) before it draws back: the hero who
  dodged the strike shoots it there. Before it, a head drew back at once
  (about 30 open frames) and the ranged kits had to shoot aiming heads,
  standing in the strike to do it.
- **Volleys sized for minutes, not 12 s.** Act I fires three stacked
  streams every 160 frames (was five every 30); Three Heads / the blood
  cross fire every 150 / 140 / 120 frames in Acts II / III / IV (was 40 /
  36 / 34). A head within 40 px of the hero does not spit (`hy_close`):
  that lane hit on the frame it spawned.
- **No shared area strike.** Its burst spawned on the hero (most shot hits
  at 255 HP, all at age 0). The blood pools and vents are the Hydra's floor
  attacks instead, as Bogheart's flood and the Wyrm's ice replace it.
- **Easy** keeps half head pools, 30% HP and the shared Easy doom rules;
  its pools live 1.5x and re-pour every 360 ticks (not 300), so two
  stumps' pools never fill the floor's four slots.
- **Pilot** (`quintra_pyboy_env.py`, `run_pyboy_checkpoints.py`):
  it reads `HH_TELL` and the locked depth, so a tell marks the strike's own
  box; it targets a spent head first (stuck or drawing back), then any open
  one, as a person waits out a bite and then punishes it; and an aim tap re-pressed in a tell
  no longer dodge-dashes the hero back into the strike (Corvin took 29 of 43
  damage that way); the coil's walls reach feet row 7, since a sprite top at
  y 44-47 touches row 5's art and a tell now sends the pilot up as well as
  sideways. The generic doom shelter (#1621) takes the island.
- **Tests:** `test_hydra_bloodtide.py`, modelled on `test_bog_swallow.py`:
  closed scales refuse shots; head pools wither early but never the last
  head; omen ≥ 150 frames and quiet (no shot, floor patch, Hydraling or
  strike) and the recover too; the island the omen picks is the farthest
  within reach, and some island is within 3/4 of the omen from every feet
  cell; strike to one heart, Easy keeps a heart, the island spares; a head
  withered in the omen opens the second island; pools pour and drain
  exactly; Hydralings are red, tagged, two an act. Existing tests follow the
  window: `test_huge_hydra` samples head motion per logic tick (a lag frame
  showed two ticks at once), `test_hydra_coil` fires at an open head and
  checks Thunder on shut and open heads, `test_hydra_bloodtide` checks
  splash the same way, and `test_pilot_hydra` passes a phase on a kill or
  100 HP dealt in 40 s (the sum of drops, as an act refill hides damage).
  Shared tests hold the heads open as they hold Harkstone, the Wyrm and
  Bogheart (`quintra_harkstone.keep_open`); the hit guard (#323) is measured
  without the bar (pools held, the act mirror `hy_act` held at Act IV).

## 7a. Balance, as built (stage-8 `balance_arena`, 8 seeds a hero)

| build | average wins | median | skilled wins | median |
|---|---|---|---|---|
| main (67 HP) | 37/40 | 0.2 min | 40/40 | 0.2 min |
| 255 HP, tell 10 | 0/40 | - | 4/40 | 0.9 min |
| + tell 24, scales, volleys x2, no area strike, phase 128 | 0/40 | - | 0/40 | - |
| + volleys 96-120, no point-blank spit, tell 36 | 11/40 | 3.4 | 8/40 | 3.3 |
| + tell 44 locked depth, pilot dash fix, Act I 3 streams | 7/40 | 2.4 | 12/40 | 3.0 |
| narrow window (from the tell), phase 64 / 96 / 128 | 0-1/40 | 3.0-3.6 | 0-5/40 | 2.9-3.8 |
| wide window, phase 192 | 3/40 | 3.5 | 6/40 | 3.3 |
| wide window, phase 255 | 6/40 | 3.5 | 3/40 | 3.2 |
| + spells ask `hydra_shut`, pilot coil row 7 (phase 192) | 2/40 | 3.4 | 3/40 | 3.1 |
| + punish window, pilot punishes spent heads (phase 192) | 7/40 | 3.0 | 6/40 | 2.6 |
| **+ phase 255 (shipped)** | **4/40** | **3.0** | **10/40** | **2.8** |

Shipped: average 4/40 (10%) across Wolfkin and Sauran, median win 3.0
min; skilled 10/40 across Wolfkin, Picsean and Vespine. Every row is 8
seeds a hero, so a hero's rate carries about 7 points of noise. The median
average-tier win sits at 3.0 min, under the bar's 3.5: the length knob is
spent (255 HP, full refill each act), so more length is a follow-up (the
Bloodtide's gap, the idle between strikes). Corvin wins in no variant: it
dies at 1.0-1.5 min median, mostly to bites. A ranged follow-up, as
Bogheart's was.

## 8. Build order

1. Spec (this file).
2. Head pools and the wither rules.
3. Bloodtide.
4. Pools and vents.
5. Hydralings.
6. Tests and pilot.
7. Arena and phase HP.
8. Independent review, then a PR to the lane1 queue.
