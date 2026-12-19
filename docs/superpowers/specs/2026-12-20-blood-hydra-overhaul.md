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

## 7. HP, Easy, pilot, tests

- **Phase HP** `HY_PHASE_HP` added at each act (Normal only), the length
  knob. Easy keeps half head pools and the shared Easy doom rules.
- **Pilot:** the generic doom shelter (#1621) takes the island; the
  per-fight floor read (#1627) takes the pools and vents. The pilot targets
  the nearest living head already (`hydra_target`).
- **Tests:** `test_hydra_bloodtide.py`, modelled on `test_bog_swallow.py`:
  omen ≥ 150 frames and quiet; island reachable from every feet cell; strike
  to one heart, Easy keeps a heart, island spared; a head withered in the
  omen opens the second island; head pools wither early but never the last
  head; pools and vents restore exactly; two Hydralings an act, none in an
  omen, no hearts. The existing Hydra tests keep passing.
- **Balance:** stage-8 `balance_arena`, 8 seeds a hero, both tiers, against
  main's baseline.

## 8. Build order

1. Spec (this file).
2. Head pools and the wither rules.
3. Bloodtide.
4. Pools and vents.
5. Hydralings.
6. Tests and pilot.
7. Arena and phase HP.
8. Independent review, then a PR to the lane1 queue.
