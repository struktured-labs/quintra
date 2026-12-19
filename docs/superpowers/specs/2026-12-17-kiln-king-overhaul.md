# The Kiln King: the stage-3 Colossus, rebuilt (#1480)

Status: **design**. Parent #1444. Related: #1443 (tile bodies after defeat),
#579 (arena-door CONTINUE), #661 (stage 1-3 soak), #1481 (the ranged-hero
spread on Harkstone and Briar Crown).

The stage-3 Colossus (Ember Depths) is a pack of five **Kilnbacks** that
fuse into **Cinder Rex**. Its door card reads "THE KILN KING". This
overhaul keeps the pack, and turns Rex into what the card promises: **a
walking kiln**, a large BG-tile body with a firebox mouth and three
chimneys on its back.

The design is built so every hero has a way in from day one. Harkstone and
Briar Crown both left Corvin, Picsean and Vespine far behind (#1481): their
openings were close-range or needed lanes through the boss's own body.
Here each act has **a ranged route and a close route**, and the bot's view
of both is part of the build (§11), not an afterthought.

---

## 1. The bar

Duskharrow's lessons are written up in the Harkstone doc (§1 of
`2026-12-16-harkstone-overhaul.md`). The ones this design leans on:

- **Every picture is a timer.** The kiln's poses (door shut, door glowing,
  door open, chimneys smoking) are read from the countdowns the fight runs.
- **The gimmick turns the player's verb.** Shooting the body is useless,
  but shooting a *venting chimney* chokes it, and three chokes blow the
  door open.
- **One special projectile with special rules:** the slag bomb (§5).
- **Phase changes are events:** a freeze, the shots cleared, a voice cue.

What Harkstone and Briar Crown taught:
- The bot must be able to *see* the mechanic before tuning means anything
  (Briar's first playtests measured a bot shooting armour).
- An open window must be long enough to walk to. A window that opens far
  from the hero needs at least ~3 s.
- A moving BG body must repaint every cell whose meaning changes, not only
  cells whose occupancy changes (Briar's review).

## 2. Today's fight, and what stays

Today (studied from the code on main 05881d038):
- **Phase 0, the pack:** five 16×16 OBJ Kilnbacks run four patterns
  (Wheel, Press, Brandwalk, Broken) on a 184-frame cycle. The last body
  peels away with its vent open for 44 frames. Each fall leaves a pool and a
  half-heart.
- **Phase 1:** the husks converge into Rex.
- **Phase 2, Rex:** a 48×32 OBJ body (24 sprites, OAM 16..39). Four
  patterns on a 160-frame cycle (Furnace Breath lane walls, Slag Spit,
  Kiln Stomp, Charge + tail slam). The head opens for the back half.
- **Phase 3:** at 1/6 HP Rex splits back into husks for 64 frames.
- **The shared phase driver** also freezes the fight at ½ and ¼ and runs
  the area-cross attack from phase 1.
- Fire pools are BG tiles (bank-1 BG 64..71), warned, fair-placed.
- Two transform hearts and a heart per fallen Kilnback.
- **HP 57** on Normal (24% of 240). Dies with no animation and no wreck.

**Kept:**
- The pack as Act I, with its four patterns, the peel and the vent window.
  It is the best part of today's fight and already reads well.
- The fire pools, their art and their fairness rules (`cinder_fire_add_fair`).
- The phase hearts and the kill hearts (the heal budget).
- The metamorphosis, now ending in the kiln instead of Rex.

**Retired:**
- The 24-sprite OBJ Rex. Its OAM goes back to the fight's shots and FX.
- The 1/6 split (the reprise): the kiln's Act IV replaces it.
- The generic area cross from `boss_phase.c` for this fight. It overlaps
  the kiln's own floor attacks, and the kiln has enough to read.

## 3. The Kiln King

A squat brick kiln on four stubby legs, **64×48 px (8×6 BG tiles)**, cute
rather than menacing: round shoulders, a big firebox door for a mouth, two
ember eyes, and **three chimneys** along its back. It is drawn in the arena's
BG map and moved by redrawing it in 8 px steps, like Harkstone. A kiln is
heavy, so 8 px lurches with a thud read as weight, not as a limitation.

Its state shows three ways at once, as Duskharrow's does:
- **The door:** shut (dark), glowing (tell), open (white-hot: the weak
  point).
- **The chimneys:** each is cold, smoking (venting) or choked (slag-capped).
- **Its palette:** the body's BG palette warms as its heat rises (§7).

## 4. Acts

The act is set by HP, like Briar Crown's four acts (FOUR_ACTS): ¾, ½, ¼.

### Act I: the pack (full to ¾)

Today's pack fight, unchanged in rules. The pack ends at ¾ HP, not at ½:
Kilnbacks fall on (hp − ¾) split into five steps. Then the metamorphosis:
the husks converge, the fire band rises, and the kiln is drawn where they
met.

### Act II: the kiln wakes (¾ to ½)

The kiln walks the arena in 8 px lurches toward a spot 56–72 px from the
hero, and cycles three attacks:

- **Stoke** (the close route's window). The kiln plants, the door glows for
  24 ticks (tell: the door tiles brighten and the eyes narrow), then the
  door **opens for 72 ticks** while it breathes a short flame tongue
  straight ahead (a 3-tile lane of pools in front of the door, warned). The
  open door is the weak point: hit it from either side of the tongue.
- **Smoke rings** (the ranged route's window). One chimney at a time
  vents: it puffs grey for 16 ticks (tell), then smokes for 96 ticks,
  firing a slow ring of 6 shots every 32 ticks. **A shot that lands in a
  smoking chimney chokes it** (it caps with slag: a new tile). Choking all
  three blows the door open in a **backdraft** (§5): a long, safe window.
- **Lurch** (pressure). Three 8 px lurches toward the hero, each with a
  thud and a ring of 4 slow embers. Telegraphed by the kiln rocking back
  (a 1-tile redraw lean) for 12 ticks.

### Act III: the bellows (½ to ¼)

The stunner act (§7). The kiln roars; the floor's mortar seams light up as
**lava channels** (BG tiles) in a pattern that sweeps the arena; the kiln
glows hotter. New:

- **Slag bombs.** Each choked chimney can be re-lit by the kiln: it coughs
  a slag bomb (the special projectile) that arcs to a marked cell and
  leaves a pool. The bomb's landing cell is marked 32 ticks ahead. Re-lit
  chimneys smoke again and can be choked again.
- **Channels.** Every few cycles, two lava channels light across the arena
  (one row band, one column band), warned 40 ticks as cracked-orange seams
  before they burn for 64. The kiln never lights a channel under the hero's
  only way out: at least one quadrant stays clear.
- Stoke's open window drops to 56 ticks; the smoke cycle quickens.

### Act IV: slag (¼ to 0)

The kiln is failing. **Bricks fall off** as it takes damage: body tiles
swap to cracked and then broken tiles, row by row from the top, and the
chimneys collapse one by one (one per eighth of the last quarter). With
fewer chimneys, the choke route needs fewer chokes (all remaining ones).

- **Meltdown charge.** It charges in 8 px steps across the arena toward
  the hero's row, trailing pools. Telegraph: 20 ticks of rocking and a
  door flare. **A charge that ends against a wall cracks it open** for a
  stagger (the third route: bait it into a wall).
- The lava channels keep running, now one band at a time but faster.

## 5. Ways to win

1. **Stoke (close route).** Hit the open door during Stoke. It is open for
   72 ticks (Act II) and in front of the kiln; Wolfkin and Sauran do best.
2. **Backdraft (ranged route).** Choke every smoking chimney (three in Acts
   II–III, fewer in IV). The door blows open for **150 ticks** and the kiln
   is staggered in place, so the hero can stand anywhere in range. The
   chimneys sit on the kiln's back row, one tile above its top edge, and are
   reachable from a straight lane above or to either side of the kiln: a
   ranged hero's natural distance.
3. **Wall crack (bait route, Act IV).** Stand with a wall behind you on the
   charge's row and step aside on the tell: the kiln hits the wall, cracks
   and is staggered open for 90 ticks.

Damage outside an open door is still zero (the armour clink and sparks stay).

## 6. Telegraphs

| attack | tell | time |
|---|---|---|
| Stoke | door glows, eyes narrow | 24 ticks |
| Flame tongue | ring tiles on the 3 cells in front of the door | the fire pools' warning (≥24) |
| Smoke ring | chimney puffs grey | 16 ticks |
| Lurch | the kiln leans back one tile | 12 ticks |
| Slag bomb | landing cell marked (ring tile) | 32 ticks |
| Lava channel | seams crack orange | 40 ticks |
| Meltdown charge | rocking + door flare | 20 ticks |

Every hit is 1 (before the soak), as with Harkstone and Briar Crown.

## 7. The visual-stunner moment

At ½ HP the kiln **roars white-hot**: the arena freezes for the act change,
the kiln's BG palette ramps from brick red through orange to white over 32
frames, the screen shakes, and the floor's mortar seams light up in a wave
that spreads out from under the kiln across the whole arena, then settles
into the first channel pattern. A cute kiln that suddenly glows like the sun.

## 8. The body: BG tiles that walk

- **Size:** 8×6 BG tiles (64×48 px), in VRAM bank 1, on its own BG palette.
- **Tiles:** about 30 unique tiles (the body's interior repeats brick), plus
  door states (shut, glow, open: 3×2 tiles each), chimney states (cold,
  smoking, choked, broken: 1×1 each, three chimneys), and cracked/broken
  variants for Act IV. Budget: about 60 bank-1 BG tiles. Free in the Ember
  arena: bank-1 BG 7..63 (except 26/27) and 72..125 (the fire pools keep
  64..71).
- **Moving:** an 8 px lurch redraws the body at its new cell. Only the
  cells that change are written: the leading edge's column or row, and the
  floor restored behind it, from the saved floor tiles (as the fire pools
  restore theirs). Writes are spread over frames like Briar's pollen columns
  so no frame does a whole 8×6 block plus the floor.
- **Fire pools under the body:** a pool never lights under the body; the
  body draw and the pool draw share one ownership rule (the pool code's
  `vram_peek` save/restore is reused).
- **Contact:** the body's cells are contact damage (1) and block the hero;
  shots on the body clink, except on an open door or a smoking chimney.
- **OBJ:** only the ember eyes and the flame tongue/smoke puffs are OBJ
  (about 6), down from Rex's 24.

## 9. The wreck

On the kill the kiln **cools and collapses**: the chimneys topple, the door
falls in, the body slumps into a heap of cracked, cooled grey-black slag
and bricks (a new 8×4 tile block where the body stood, centred on its
footprint), with a few ember dots fading out (FX). The wreck is redrawn
with the arena (the arena-draw hook, as Briar's), never blocks or hurts,
and keeps the doors clear.

## 10. HP, soak and Easy

- **HP:** today 57 on Normal (24% of 240). The target is set in playtest;
  expect about 100–130, as the kiln's windows are rationed like Harkstone's.
- **Soak (#661):** stage index 2's share stays 25 to start, tuned per hero
  in playtest.
- **Easy:** HP 30% of Normal (as built; Harkstone's Easy share, for the
  same reason: at full HP the mGBA Wolfkin pilot left it at 71 of 158
  after 7,800 frames); Stoke and the backdraft open 1.5× longer;
  chimneys smoke 1.5× longer (more time to choke them); channels warn 60
  ticks; no Act IV charge.
- **Boss Rush and the post-win descent** keep their own HP scaling; checked
  in playtest.
- **CONTINUE:** #579's arena-door save is untouched.

## 11. The bot, and playtest

Before any tuning, the pilot must be able to use each route (Briar's lesson):
- `observe()` gives the kiln hostile a body hazard (its cells), and a
  `kiln_target`: the open door if it is open, else the nearest smoking
  chimney. Both are drawn on screen, so this leaks nothing a player can't see.
- The closed kiln is still a hostile (today the closed Rex vanishes from the
  pilot's list).

Acceptance (`balance_arena --skills average --stages 3 --kinds boss`, every
hero):
- first-try win rate 0–10%;
- a winning attempt of 3–8 minutes that reaches Act IV;
- no hero takes more than 1 HP in any 2 s from one combination;
- **no hero is walled out:** each of Corvin, Picsean and Vespine brings the
  kiln below half in a majority of fights.

Route coverage with scripted runs: Stoke only wins; Backdraft only wins;
a wall crack is reachable in Act IV.

Tests to re-pin (from the study): `test_colossal_cinder`, `test_cinder_big`
(the Rex OAM layout becomes the kiln's), `test_cinder_absorb`,
`test_cinder_hit_feedback`, `test_cinder_rex_pose` (retired with Rex),
`test_boss_identity` (HP), `test_boss_movement`, `test_colossus_signatures`,
`test_convergence_boss_cap`, `test_boss_bar`, `test_boss_defeat_art`,
`test_boss_phases` (four acts), the OAM-cap tests, `test_perf_survey`, the
stage-3 checkpoints, and the quintra-assets Rex golden test.

## 12. Art (budget $3–5, GPT Image 2 only, no Gemini)

The sprite-eval pipeline, `gpt-image-2.6-sunburst`, a Claude-only judge,
cute weighted 3×.

| piece | size | runs |
|---|---|---|
| Kiln, door shut, chimneys cold | 64×48 | 1 |
| Door glow/open + chimney states | from the kiln winner, cut into tiles | 1 |
| Act IV cracked/broken kiln | 64×48 | 1 |
| Wreck: cooled slag heap | 64×32 | 1 |
| Lava channel + seam tiles | a 32×8 strip (4 tiles) | 1 if budget allows |

About 4–5 runs, ~$3. grokbot is asked before any spend past $5.

## 13. Build order

1. Card and name stay; the kiln body as a static BG block with its tiles
   and the hostile anchor at the door; Rex's OBJ draw retired; tests
   re-pinned to the kiln. (Placeholder tiles first.)
2. Act II: lurch (with the body move), Stoke and the door, smoke and
   chokes, backdraft. The bot's `kiln_target` and body hazard.
3. Act III: palette ramp, seam wave, lava channels, slag bombs.
4. Act IV: falling bricks, collapsing chimneys, meltdown charge, wall crack.
5. Art pass. Wreck.
6. Playtest and tune. Independent review. PR to lane1.

New code goes in **a new bank, 52** (`kiln.c`, `kiln_draw.c` if needed).
Banks 9 and 18 (today's Cinder code) are at their floor, so they get
one-line hooks only.

## 14. As built (deviations from the plan above)

The fight shipped as §3–§9 describe, with these changes, each found in
playtest or review:

- **Armour, one readable rule.** Above the brick line (BY+12) only a
  *smoking* chimney catches a shot, and chokes. Chimney c spans
  rx 10..55, `c = (rx − 10) / 15`. Every other shot up there flies past.
  Below the line, the body (x+4..x+60, down to BY+46) is brick: spark and
  clink. The exception is the open door, whose columns (x 22..42) pass
  from the door's top **down through the sill**, so a ranged hero standing
  well below the kiln is not clinked by the sill (§11 measured this:
  Vespine, Picsean and Sauran did 0 damage beyond 8 px before the fix).
  The armour bumps the pack's `cinder_armor_sparks` / `cinder_clink_count`,
  so `test_cinder_absorb` sweeps the whole body for silent absorbs, and
  `test_cinder_hit_feedback` pins damage versus clink.
- **The body does not block; it burns and pushes.** §8 planned blocking
  cells. As built, touching the brick costs one hit and **pushes the hero
  out** to the nearest open face (`push_out`, under the
  `room_player_push_clear` contract). A dash or a knockback that ends
  inside costs one hit, not a burn every time the i-frames run out.
  Blocking cells would have meant writing the moving body into the
  collision map; the push gives the same rule with none of the trap risk.
- **Acts.** Act II alternates Stoke and the smoke cycle (one chimney at a
  time, a 6-shot ring every 32 ticks) with idle lurches at 40 and 100
  ticks. Act III resets the chimneys, ramps the heat to white over 16-tick
  steps (a 12-shot seam wave and a shake at the top), settles to heat 3,
  pours channels (size-3 pools west and east of the foot, plus two south,
  warned 40 ticks, 60 on Easy) and lobs slag bombs. Act IV swaps the whole
  body to the cracked tile set (not row-by-row brick loss), drops a brick
  bomb every 32 ticks, and alternates Stoke and the meltdown charge (no
  charge on Easy). The chimneys are gone in Act IV, so its routes are
  Stoke and the wall crack.
- **No OBJ.** Eyes, puffs and the flame tongue are BG tiles or fire pools.
  The pack's OAM window (4..39) goes back to generic entities when the pack
  fuses (`test_cinder_big`).
- **The wreck** is a full 64×48 tile set (`kwreck`) in the body's place,
  redrawn by `kiln_repaint` after the Pack screen (`test_kiln_king` §6).
- **Name.** The Boss Rush card and the title barks say KILN KING.
- **The shared area blast** is off for Ember (boss_phase.c), like Briar
  Crown's: the kiln's channels and bombs are its warned ground.
- **Backdraft softens the brick.** In playtest, Picsean choked all three
  chimneys from above, but a shot from above or the side meets brick before
  the door. Two backdrafts did 0 damage while it walked around the body.
  During a backdraft every body shot below the chimney band now goes
  through the shared shot pipeline (`combat_apply_player_shot_hit`), so the
  ranged route pays from any side, as §5 intended.

### Balance (as tuned)

- **HP 158** (66% of 240). **Hit share 50%** (`colossus_hit_pct`; it was
  25 for Rex). Sauran takes 150% of that share; Vespine takes 75% of her
  usual 3/4.
- Pilot fixes came before tuning. Aim taps and route steps pressed melee
  heroes into the burning brick, and the dash re-press lunged into it, so
  the controller now drops any pad bit that would enter the contact box.
  `observe()` exposes the backdraft (`kiln_soft`).

`balance_arena --skills average --stages 3 --kinds boss --boss-frames 30000`,
seeds 1–20 (100 fights; Vespine re-run after her share):

| hero | wins | kiln under half | boss HP left (median) |
|---|---|---|---|
| Wolfkin | 0/20 | 17/20 | 56 |
| Sauran | 2/20 | 17/20 | 59 |
| Corvin | 2/20 | 15/20 | 45 |
| Picsean | 0/20 | 14/20 | 71 |
| Vespine | 2/20 | 20/20 | 47 |

- **6% first-try wins.** Winning attempts run 1.9–4.3 minutes through all
  four acts (Sauran 3.5, Corvin 3.0, Vespine 3.9 and 4.3).
- The worst burst is 3 half-hearts in 2 s, the pack's Act I included.
- The tuning path:
  - soak 25: 41/50 once the backdraft was soft;
  - soak 50: 13/50, with Sauran at 8/10;
  - Sauran at 2×: Sauran 0/10, dying in 48–190 s;
  - Sauran at 1.5×, 148 HP: 14/100;
  - 158 HP: 4/100, but Vespine got the kiln under half in only 6/20 fights;
    her share fixed that.
- The Sauran and Wolfkin spread goes to #1481.
- **Boss Rush** keeps 60% of the campaign share, as before (94 HP).
- **Easy** keeps 30% of the HP (47), as Harkstone does. At full HP the mGBA
  Wolfkin pilot left the kiln at 71 of 158 after 7,800 frames, and
  `test_wolfkin_shop_exit`, whose route from the stage-3 sanctuary crosses
  this fight, failed. With the cut it passes, and the contracts are 34/34.
- The unused Rex OBJ art (bank 18) is left for a cleanup follow-up.

### Review fixes

The independent review found four bugs, all fixed:
- A pool that burns out on the body gives back brick (`kiln_cell`), not
  floor. `test_kiln_king` lands a slag bomb on the kiln's foot.
- `kiln_dead` clears when a live fight starts. The boss room's
  `room_counter` repeats in the next run and in Boss Rush, so the old
  wreck used to show.
- `armor()` resets its per-frame Convergence cap each frame.
- The shut kiln turns the hookshot away (`kiln_shut`), as the shut Briar
  Crown does.

### WRAM

Main sat at the 384-byte stack floor after Briar Crown (#1478). The kiln
keeps no copy of the floor under its body (it was 96 bytes). Transparent
cells and the cells it leaves are rebuilt by `room_floor_cell`
(room_cell.c, from #1464), which also serves the fire pools. The far
chamber of the 28-tile arena (columns 20..28) is not in `room_tilemap`;
`room_floor_cell` repeats `tiles_prepare_crystal_wide_arena`'s floor
there.
