# Briar Crown overhaul: the Storm Serpent, rebuilt (#1467)

Status: **design**. Parent #1444. Sibling #1445 (Harkstone, PR #1464).
Related: #1443 (tile bodies after defeat), #579 (arena-door CONTINUE),
#661 (stage 1-3 soak).

The stage-2 Colossus, Verdant Hollow's boss, is **BRIAR CROWN**. Its music
cue has carried that name since the boss scores were written
(`music_boss_score.c`: "the hollow's rising E-G-B call, now a thorned
fanfare"). Today the fight itself is the STORM SERPENT, whose door card reads
"COIL OF THE ROOTS / ROOTS FED IT RAIN / NOW IT EATS STORMS".

This design keeps that card's story and makes it literal: **a briar that
wears a crown.** The coil is a living thorn hedge drawn in BG tiles across
the arena. The head is a rose-bud crown that stays shut until the hedge is
hurt.

---

## 1. The bar: Duskharrow, and what Harkstone added

The Duskharrow lessons are in #1445's doc, §1. In short:
- every picture is a timer;
- a three-beat cycle read three ways (pose, HUD, palette);
- the gimmick turns the player's verb against them;
- one special projectile;
- movement with a tell and an arrival;
- never a still picture;
- phase changes are events.

What Harkstone (#1464) added, and this boss keeps:

- **Armour with a reason, and a window with a rule.** The core is shut unless
  the player earns the opening. Damage comes in readable bursts, not chip.
- **Every hit is 1.** Lethality comes from attrition and position, not
  spikes. Harkstone's 60-fight run measured a max burst of 1 HP per 2 s.
- **Armour on every path.** Shot collision is not enough. `magic.c hit_body`,
  the Picsean Vortex, Max-Will FX (`will_maxfx.c fx_hit`), the hookshot
  (`hook_strike`), status DoT and splash shots all have to ask the boss.
  #1464's `harkstone_shut(j)` is the pattern; Briar adds `briar_shut(j)` at
  the same call sites.
- **Kill time is one winning attempt** (grokbot, #1445). Target 3–8 minutes
  showing every act, with 0–10% average-tier first-try wins.

## 2. Today's Storm Serpent, and what stays

Read from `enemy_serpent*.c`, `serpent_shield.c`, `render/serpent_body.c`,
`colossus_signature.c` case 1 and `enemy_boss_volley.c` case 1.

- **The body is already BG tiles.** 48 trail points at about 8 px spacing go
  into a 17×32 cell bitmap (`serpent_body_cells`), drawn with 9 plate-edge
  tiles at 55..63 on BG palette 6. The arena is 28×17 tiles (224×136 px).
- **The head is 12 OBJ** (32×24, OAM 4..15), closed in VRAM bank 0 and with
  the open jaw in bank 1 at 128..139.
- **Feed (state 0):** four turns per growth level. Turn 3 is food. Eating
  grows the tail by 12, up to 48 segments.
- **Constrict (state 1, 96 ticks):** storm pulses every 6 ticks, a chase, then
  a bite within 60 px.
- **Unwind (state 2):** walks four corners. The plates go slack (grey), and
  shots pass.
- **The plated tail blocks shots** unless it is unwinding, or the shot is a
  bomb, splash, hook, vortex, Convergence, Howl or Will-wave.
- **Volley:** every 30 ticks, 6 shots from the head, mid-tail and tail tip.
- **Coil Tempest** fires at ½ and ¼ HP.
- **HP 76** (240 × 32%). Easy is the same. Two phases.

**Kept:**
- the trail-history body and its cell bitmap;
- the 9-tile edge drawing;
- the head as 12 OBJ;
- the feed route (renamed: it eats rain clouds, see below);
- the plated-hedge shot block;
- the 28×17 arena and its doors.

The body is a real 48-segment BG mass that moves, which is the "large
BG-tile body". The crown stays OBJ because it moves per pixel and must be
the fast, readable detail.

**Retired:**
- unconditional head damage;
- the slack-plates-on-unwind window (replaced by pruning, §5);
- the 60 px bite (a near-unavoidable hit);
- the two-phase structure.

## 3. Name, card and look

- **Name:** `BRIAR CROWN` everywhere the Serpent is named: `lore_text.c`,
  `rush_card.c`, `boss_rush.c` ("BRIAR"), and both `dialog.c` hints.
- **Card:** "COIL OF THE ROOTS / ROOTS FED IT RAIN / IT WEARS THE STORM".
  The first two lines stay. Card and hint lines fit 19 characters.
- **Hints (`dialog.c`):** "ROOTS REMEMBER FIVE / SPARKS BEFORE KINGS / A
  CROWN WAITS SHUT" and "THE BRIAR FEEDS / ^1PRUNE^0 ITS BUDS / ^3SNAG^0 THE
  ^4CROWN".
- **Look, cute over accurate:**
  - The crown is a fat rose-bud head with a ring of leaf-points like a crown,
    two round eyes peeking out between closed petals, and a tiny thorn
    "fang" on each side.
  - Open (bloom), the petals fold back into a pink-white rose, with a glowing
    yellow heart: the weak point.
  - The hedge is a braided green briar with hooked thorns. Its edges are
    the 9 plate tiles, redrawn.
  - Buds are small round pink knots on the hedge.
- **Palettes:**
  - Crown: OBJ 6 (`boss_stage_pal[1]`, the Verdant ramp).
  - Hedge: BG 6, which it already takes from the Serpent. Three modes,
    green / withered tan / hit-flash, plus a fourth, bloom (§6, Act III).
  - No other BG slot is free in the arena. 0–4 are the room (floor, wall,
    crystal/door/portal, door, crack), and **5 and 7 are the HUD's**
    (`render/hud.c:118-121`).
  - Buds: OBJ 7, the shot palette slot.

## 4. Signature gimmick: it grows, and you prune it

The hedge is the boss. It eats rain clouds to grow (the Serpent's feed
route, with the food cue redrawn as a small cloud). As it grows it sets
**buds** along itself. The crown is shut (armoured) unless the hedge is
hurt.

### Buds

- A bud appears on a hedge cell every `BUD_EVERY` landings of the trail
  head. A landing is the trail head crossing into a new 8 px cell after a
  turn; in practice this is every ~40–60 ticks.
- At most 3 buds stand at once. A new bud picks the trail point
  `24 + 8k` (k = 0, 1, 2) segments behind the head, so the buds are always
  mid-hedge, never on the crown.
- A bud is a 16×16 OBJ (4 OAM, OAM 16..27 for three buds). The serpent case
  already starts other entities at OAM 16, so buds take 12 of the 16
  shared OBJ. Shots keep OAM 28+, and §9 audits the OAM budget.
- **Swelling tell:** a bud grows over 32 ticks (frame 0 → frame 1), then
  holds ripe for 240 ticks, then closes (a 16-tick shrink) and is gone.
- **Pruning:** a ripe bud takes 3 hits (any player shot, blade, spell or
  splash; the hedge's shot block does not cover buds).
  - The bud pops into a petal burst (FX).
  - The hedge **withers from that bud to the tail tip**: those cells switch
    to the withered tile set (tan, drooping). Withered cells do not block
    shots and do not lash.
  - The crown **blooms** for `BLOOM_PRUNE` = 60 ticks (open, damageable).
  - Withered segments regrow at 1 segment per 16 ticks, from the bud point
    outward.
- An unripe (swelling) bud shrugs off hits with a leaf-flick FX. This shows
  that the timing matters.

### Bloom

- While blooming, the crown's petals are open (bank-1 open art) and the
  heart glows (OBJ palette pulse). Any player damage path hits the crown
  normally.
- Shut, the crown is armour on every path (§1): it flashes and clinks, and
  `briar_shut(j)` returns 1.
- A bloom ends with a 12-tick close (petals fold), then it is shut again.
- The music's bridge marks the window: `boss2` drops to its B section for a
  bloom, if the bank allows (stretch).

## 5. Armour, damage and contact

- **Crown (the only damage point):** armoured unless blooming or snagged
  (§7).
- **Hedge:**
  - Blocks player shots unless withered, using the existing
    `serpent_tail_blocks` plus a withered check.
  - Convergence, Howl and Will-wave still cut through it (kept). Bombs and
    splash still pass. Splash at a bud counts as a hit (§4).
- **Thorn contact:** the hedge lash stays (`serpent_tail_contact`); its cost
  is every boss's (`2026-12-25-boss-touch.md`). Withered cells never lash.
- **Every other Briar hit is 1** (`BR_HIT`): shots, the lunge and thorn rain. Easy
  is 1 as well; Easy differs by timing (§10).
- **Retired:** the 60 px bite. The constrict charge ends in a lunge instead
  (§6, Act II).
- **Statuses:** poison or burn on the crown stop when it shuts, as with
  Harkstone. A burn on a **hedge cell** is the third route (§7).

## 6. The fight: four acts

The acts are by HP, at 75 / 50 / 25%. Each change is the Duskharrow event:
a 40-tick stagger, shots cleared, a voice cue and a HUD flash. The new act
also gets a one-line bark in the strip under the HUD (lore A6's wayfarer
bark strip, `test_colossus_card_barks`), if the bank budget allows.

### Act I: Sprout (100–75%)

- The feed route as today, growing to 48 segments. Buds start at growth 2.
- **Volley:** thorns and petals, four beats an act (#1766; they replaced the
  aimed 3-fan "Thorn Darts"). See the bullet kit spec's Briar Crown section.
- No constrict yet. Act I teaches pruning: buds are frequent (`BUD_EVERY`
  2), and the hedge is short enough to walk around.

### Act II: Hedge (75–50%)

- At full growth the cycle becomes feed → constrict → **lunge** → unwind.
- **Constrict:** the briar draws its coil in for 72 ticks. Storm pulses as
  today, but they are a 4-way cross at speed 1, and harmless where the hedge
  is withered.
- **Lunge (the special projectile):** the crown marks a straight 8-way lane
  for 36 ticks (24 until §17).
  - The tell: thorn-sprout FX dots run down the lane every 4 ticks, plus
    `SFX_TICK` at 12.
  - Then the crown dashes 3 px/tick down the lane to the arena edge, and the
    hedge follows it.
  - Lane hit is 1. The lane is fixed when the tell starts, so a hero who
    moves off it is safe.
- **Snag (way to win 2, §7):** if the lunge lane crosses a live hedge cell
  that is more than 12 segments behind the crown, the crown tangles in its
  own briar at that cell.
- **Unwind:** as today, walking the four corners. Buds may still appear.
  The hedge stays plated (no slack window): pruning and snagging are the
  windows.

### Act III: Bloom (50–25%), the visual stunner

- On entering the act the whole hedge **bursts into flower**:
  - BG 6 switches to its bloom mode at once, where index 3 becomes petal
    pink and white. The green briar tiles use index 3 only for small thorn
    highlights, so they barely change.
  - Then a wave runs from the crown to the tail tip, two cells a frame,
    swapping each cell to a **rose-hedge tile**, which is mostly index 3. The
    tiles carry the bloom, not a palette, and no new BG slot is needed.
  - Petals (8×8 FX) drift up from 6 cells.
  - The room's floor palette lifts by one shade, Harkstone's Act IV in
    reverse.
- **Pollen Storm (replaces Coil Tempest):** while the hedge is in bloom,
  every 3rd volley is a pollen rain.
  - Four 8 px columns are marked on the floor with pollen-dot BG tiles,
    24 ticks ahead.
  - Then a slow drop of pollen shots runs down each marked column, 1 each.
  - Unmarked columns are always safe, and at least 2 of every 4 columns are
    a hero-width apart.
- Buds in bloom ripen 2× faster but hold only 120 ticks.
- The bloom fades back to the green hedge (the wave in reverse) after 480
  ticks. It happens once, on entering Act III.

### Act IV: Withering Crown (25–0%)

- The hedge **dies back**: every 32 ticks the tail tip loses a segment, down
  to 16. The briar is spent, so the crown fights in the open.
- **Thorn ring:** 12 ticks after each unwind corner, a ring of blades with one
  gap, on the hero (#1766; it was eight lanes at speed 2), 1 each.
- The lunge comes every cycle, with the same 36-tick tell (20 until §17).
- **No more buds.** The window comes from the **snag** (still possible on
  the remaining 16 segments; it gets harder as the hedge shrinks), or from
  the **Last Bloom**:
  - Every 4th unwind the crown stops at the arena centre and opens for 50
    ticks, while firing two slow counter-rotating spirals.
  - The spirals have a fixed gap of 2 directions, so there is always a safe
    lane.

## 7. Ways to win

1. **Prune (the gardener).** Pop ripe buds (3 hits each) for 60-tick blooms.
   This is the default route. It needs shot routing round the hedge, since
   the hedge blocks shots aimed at the buds behind it.
2. **Snag (the matador).** In Acts II and IV, stand so the lunge lane
   crosses an older part of the hedge.
   - The crown tangles for `BLOOM_SNAG` = 120 ticks, open, with a 40-tick
     stagger at the start (it cannot shoot).
   - The snagged cell's whole tail-side length withers.
   - This is the high-skill fast route, like Harkstone's Refraction.
3. **Burn (the fire-starter).** A burn status or fire-element hit on a live
   hedge cell lights it:
   - The burn creeps one segment per 8 ticks toward the crown.
   - When it arrives, the crown blooms for 40 ticks and takes the burn (1
     HP every 16 ticks while open).
   - The burnt segments wither.
   - Only one burn front at a time. This is the spell-caster's route:
     Wolfkin's Moonfire, and fire items.

Every route also depends on surviving: the damage is 1 per hit, so it is
the total of chip over minutes that kills.

## 8. Death: the wreck (#1443)

- On the killing blow the crown **wilts**: its petals drop (a 6-frame FX),
  and the crown sinks.
- The wreck is drawn in BG tiles where the head was: a 32×24 **wilted crown**
  block of 12 tiles. It shows a drooping, browned rose-bud crown on its
  side, petals scattered.
- **The whole hedge stays where it died**, each cell swapped to a
  **dead-bramble** tile set: dry, broken, grey-brown thorns, with gaps
  between cells. It is a dead hedge, not a palette swap: new tiles, and the
  silhouette breaks up.
- **Non-colliding.** The wreck cells and bramble cells keep the floor's
  collision (BG art only). Shots pass. No lash.
- **Persistence:** the room records the dead hedge's cell bitmap (68 bytes,
  the existing `serpent_body_cells`) and the crown's cell in the
  cleared-arena state. Re-entry redraws them. The redraw uses #1443's wreck
  hook, as Harkstone's wreck does.
- **Palettes:**
  - The wreck uses **BG palette 0 (floor)** with dedicated tiles, Harkstone's
    lesson: BG 5 is the HUD's and BG 2 is the exit door, crystals and
    portal.
  - The crown block uses floor palette indices 2/3 for brown and dark. The
    tiles carry the look.
- **Doors:** the existing N/S/W doors open after the kill. The wreck never
  sits on a door cell, because the hedge's cell range is x 1..26, y 1..15
  and the door cells are cleared from the bitmap.

## 9. Telegraphs, every attack

| attack | tell | lead | damage | safe answer |
|---|---|---|---|---|
| Thorns and petals (#1766) | crown flash + tick | 10 ticks | 1 | weave through the lanes |
| Hedge lash | the hedge itself | always visible | 1 | don't touch live hedge |
| Storm cross | hedge sparks | 6-tick pulses, visible | 1 | stay off the 4 lines |
| Lunge | thorn-sprout dots down the lane + tick | 36 | 1 | step off the lane |
| Pollen Storm | pollen dots on 4 columns | 24 | 1 | stand in an unmarked column |
| Thorn ring | crown flash at the corner | 12 | 1 | the ring's gap, on the hero |
| Last Bloom spirals | crown opens at centre | 16 | 1 | the fixed 2-direction gap |

The oracle audit (Harkstone's open item, #1468) runs here from the start:
- each attack, with the hero reacting on the tell, must hit 0 times in 200
  trials;
- a scripted "stand still" hero shows the lead in ticks.

**OAM:**
- crown 12 (OAM 4..15);
- buds up to 12 (OAM 16..27);
- shots and FX from 28;
- arms and vortex stay at 32 (the existing `oam_cap` serpent case).

Pollen columns are BG tiles, so they cost no OAM. The pollen shots and the
thorn ring share the remaining entities. The bud cap drops to 2 in Act III
if the OAM line cap test flags it.

## 10. HP, soak and Easy

- **HP:** cap 255 at stage 1's share. Today the HP is 240 × 32% = 76. The
  target is about **110** on Normal, tuned in playtest within the 255 cap.
  As with Harkstone, the scaling is done in the spawn (the content validator
  forbids stage 1 HP above stage 2's).
- **#661 soak:** stage 1's `colossus_hit_pct` is tuned like Harkstone's
  stage 0 (17%), with per-hero cuts measured in playtest.
- **Easy:**
  - buds take 2 hits;
  - blooms last 1.5×;
  - lunge tells are 40 ticks (32 until §17);
  - no Act IV die-back (the hedge stays 48);
  - HP about 80.
- **Boss Rush and the post-win descent** keep their own HP scaling. The
  descent version gets the Normal timings. The Harkstone descent concern
  (#1468) is checked here in playtest, not left open.
- **CONTINUE:** #579's arena-door save is untouched.

## 11. Playtest and acceptance

- `balance_arena`, average tier, stage index 1, Normal, all 5 heroes × 12
  seeds.
  - First-try win rate 0–10%.
  - A winning attempt of 3–8 minutes that reaches Act IV.
  - Max burst 1 HP per 2 s.
- Route coverage, with a scripted bot per route:
  - Prune only: wins.
  - Snag only: reaches the window at least 3 times.
  - Burn only (Wolfkin Moonfire): reaches the crown at least once.
- Mutation-checked tests:
  - `briar_shut` on every direct path: spells, vortex, Max-Will, hook, DoT,
    splash;
  - bud ripeness;
  - wither and regrow;
  - snag geometry;
  - pollen columns always leave a hero-width gap;
  - the wreck persists across re-entry, does not collide, and keeps BG 5/2
    clear.
- Re-pin existing tests (§2):
  - `test_serpent_body`: kept, with briar art tiles;
  - `test_serpent_tail_shield`: plated-hedge rules plus withered;
  - `test_serpent_jaw`: bloom art;
  - `test_colossus_signatures`: Coil Tempest becomes Pollen Storm;
  - `test_boss_identity`: HP and name;
  - `test_rush_card` and `test_colossus_card_barks`: name and lines;
  - `test_boss_volley_patterns`;
  - `test_boss_movement`.
- The cart smoke and the CI-only PyBoy one-shot kill tests are checked
  first. Stage 1 isn't the smoke's boss, but `test_boss_rewards`-style kills
  of stage 1 are in the CI list.

## 12. Art (budget $3–5, GPT Image 2 only, no Gemini)

The sprite-eval pipeline, `gpt-image-2.6-sunburst`, a Claude-only judge,
cute appeal weighted 3×. Harkstone's runs cost $0.11–0.89 each.

| piece | size | runs | notes |
|---|---|---|---|
| Crown, shut | 32×24 (12 OBJ) | 1 | front view, closed rose-bud crown |
| Crown, bloom | 32×24 | 1 | from the shut winner, petals open |
| Hedge edge tiles | 9 × 8×8 | 1 | one sheet, braided briar; the green and withered sets come from one sheet + a hand-drawn droop |
| Bud | 16×16 × 2 frames | (in the hedge sheet) | |
| Wreck crown + dead bramble | 32×24 + 9 × 8×8 | 1 | |
| Rose-hedge tiles (Act III) | 9 × 8×8 | hand-made | recoloured petals on the briar tiles, then hand-edited |

That is 4 planned runs (~$3), with 1–2 reruns kept inside $5. grokbot is
pinged before any spend past $5.

## 13. Build order

1. **Name, card, hints;** HP and `BR_HIT`; `briar_shut` stub at every
   direct-hit site; tests re-pinned to the shut crown. (No art needed.)
2. **Buds and pruning:** OBJ buds, the wither/regrow cells, and blooms.
   Act I playable.
3. **Act II:** lunge and snag. **Act IV:** die-back, ring, Last Bloom.
4. **Act III:** the bloom wave (BG 6 bloom mode + rose tiles), pollen columns.
5. **Burn route.**
6. **Art pass** (pipeline). **Wreck and persistence.**
7. Playtest and tune. Independent review. PR to lane1.

Code goes in a **new bank, 51**: `briar_crown.c`, plus `briar_crown_draw.c`
if needed. This keeps clear of #1464's bank 49 so the two PRs merge in
either order. Serpent files in full banks (9: 264 B free, 8, 17) get only
one-line hooks into bank 51.

## 14. As built (what changed from the plan above)

The plan above stands as the design. These are the places the build
differs, and why.

- **Buds are BG tiles, not OBJ** (bank-1 52/53 on the hedge palette). OBJ
  buds would break the serpent's OAM layout: entities start at 16 and arms
  at 32 while the tail is active, and `test_serpent_body` expects 12 shots
  in OAM 16+. Three buds ride segments 24, 32 and 40.
- **Act II's storm cross is not built.** The constrict keeps today's
  storm-pulse FX (harmless) and ends in the lunge. The lunge is the Act II
  threat.
- **Act III's bloom is the rose-tile wave only.** BG 6 keeps its palette,
  and the floor does not lift. The wave (crown to tip, two segments a tick,
  bank-1 12/13) and the petals carry the moment. Pollen columns are BG
  tiles (bank-1 14), marked one column a tick so no frame takes 60 VRAM
  writes. The columns are 5 tiles apart, one on the hero's, so the four
  columns between two marks are safe.
- **Burn:** on arrival the crown takes the game's real burn status, not a
  bespoke 1 HP per 16 ticks, so damage and any kill go through the normal
  status path. There is a 120-tick cooldown between fronts, so a fire
  hero's every shot is not a burn.
- **Coil Tempest is gone** rather than becoming a signature: the four act
  changes (FOUR_ACTS in `boss_phase.c`) are Briar's crises.
- **The wreck** is drawn at the kill (`briar_fall`, beside Mire's roots in
  `combat.c`) and redrawn by `golem_huge_stamp` at every arena draw. That
  covers redraws in the same arena (the Pack closing), like the Golem's
  statue. The wilted crown is clamped to columns 1..23 and rows 1..12 of
  the 28×17 arena, clear of the doors.
- **Art:** the shut crown, the bloom and the wilted crown are pipeline
  winners (`gpt-image-2.6-sunburst`, Claude judge). The 8×8 bud, rose,
  pollen and dead-bramble tiles are hand-made. Two pipeline runs for the
  bramble tiles (a sparse strip, then three asked-for shapes: straight,
  curl and knot) scored 2.1/5 at best and lost to the placeholder at 8×8,
  so the placeholder stays (grokbot's call). The art spend was $3.09.
- **Easy (§10):** HP 73% of Normal. Buds take 2 hits. Blooms (prune,
  snag, burn) last 1.5×. Lunge tells were 32 ticks in every act (40 since §17). No Act IV
  die-back.
- **A bud stays on its cell.** A bud that rode its trail segment slid
  8–16 px every few frames, and the trail carried every ripe bud off in
  2–4 s (55 of 55 measured). A bud now grows on the cell under segment 24,
  32 or 40 and stays there until the tail passes that cell.
- **A ripe bud braces the hedge.** While any bud is ripe, the crawl runs at
  half pace, so a ripe bud keeps its cell for its whole window (about 5 s;
  measured 297 frames, every one closing on its timer). On a braced tick
  the tail still updates: its growth runs on `entity_anim_counter & 3`, and
  skipping the update outright left the crown waiting forever, at full
  growth, for a tail that never filled (seen as a 900-frame stall in a
  playtest). `test_briar_crown` step 7 pins that phase.
- **Tuning (playtest):** `BLOOM_PRUNE` 60 → 170 ticks. A bud sits 24–40
  segments from the crown, and 60 ticks closed before a hero reached it.
  Thorn Darts every 56/52/48 ticks by act (planned 46/44/40). Normal HP is
  36% of 240 = 86 (planned 110); Easy is about 63.

- **Acts I and III keep parts of the old motion.** Act I still runs the
  96-tick constrict, with its harmless storm-pulse FX; it ends in the
  unwind, not a bite. The lunge runs in every act from Act II, Act III
  included (the plan put lunge and snag in Acts II and IV only).
- **The Last Bloom is open for its tell too:** 66 ticks (16 + 50), not 50.
- **Fixes from the independent review:**
  - Withered and flowering are set by trail index, but the body renderer
    repaints only cells whose occupancy changed. Each 8 px step shifts the
    trail one index, so the hedge's dead half slowly went back to looking
    live while it still passed shots. The boundary cells are now repainted
    on every shift (`hedge_shift`); `test_briar_crown` step 8 checks a
    roaming hedge.
  - Act III's petals never spawned (`br_rose` is always odd).
  - An act change freezes the crown for 40 ticks; its open window now
    holds through the freeze instead of running out.

### Playtest results (2026-12-17)

`scripts/balance_arena.py --skills average --stages 2 --kinds boss
--seeds 10 --boss-frames 30000`, Normal, every hero, 50 fights each run.

The pilot needed two fixes to fight this boss at all; these are not
cartridge changes:
- `observe()` gives the crown hostile `briar_target`, the nearest ripe
  bud's cell, while the crown is shut (the bud is a distinct tile on
  screen). The pilot fires on it from a lane, or walks to one.
- Withered hedge is no hazard in `observe()`: it never lashes.

Before them, four heroes in five dealt no damage: they shot the shut crown.

| Build | Wins | Fights last | Crown HP left (Wolfkin, Sauran / Corvin, Picsean, Vespine) |
|---|---|---|---|
| Pilot fixed, buds anchored, braced (110 HP) | 0/50 | 2.4–8.3 min | 12–93 / 70–110 |
| 96 HP, bloom 170, slower darts | 0/50 | 1.9–8.3 min | 8–79 / 44–96 |
| **As tuned: 86 HP** | **2/50 (4%)** | 1.8–8.3 min | 0–75 / 38–86 |

- The two wins are Wolfkin, at 106 s and 192 s. The 192 s win passed every
  act threshold to reach 0 HP.
- Wolfkin and Sauran press the crown hard; Corvin, Picsean and Vespine
  rarely bring it below half (why is not yet measured). The hero spread
  is like Harkstone's and is left for a balance follow-up.
- Bursts: no hero took more than 1 HP in any 2 s, except one Sauran fight
  (2 HP in 2 s). That was two separate hits in a long loss with 190 missed
  dodges, not one combination.

### #1481: every element creeps (ranged spread)

Measured with a per-frame probe: every hero did about the same damage per
opening (~6), but Corvin, Picsean and Vespine opened the crown 0.7–0.9 times
a minute against Wolfkin's 4.0. 70% of Wolfkin's openings were burns. Fire
was the only element that lit the hedge, so the shooters had pruning alone.

- Ice, shadow and poison shots on live hedge now light a creep, the same
  front a burn uses (8 ticks a segment, withers the hedge behind it, 120-tick
  cooldown). On arrival it opens the crown for that element's bloom: ice
  140, poison 200, shadow 240. Fire keeps its 40-tick burn plus the burn
  status. Lightning (Sauran) lit nothing until #1726; see §16.
  The front glows in the element's OBJ palette.
- Normal Briar HP share 36 → 42 (86 → 100 HP), so parity stays in the
  0–10% band. Easy and Boss Rush keep 36.
- Tried and dropped: letting a shot one cell off a ripe bud prune it (no
  gain once creeps exist), and slack in the hedge block during a bloom (no
  change).

Average tier, Normal, 24 seeds per hero (`balance_arena` pilot):

| Briar | Wolfkin | Sauran | Corvin | Picsean | Vespine | Total |
|---|---|---|---|---|---|---|
| Before: wins | 6 | 2 | 0 | 0 | 0 | 8/120 |
| Before: median HP left | 10% | 24% | 81% | 84% | 92% | |
| After: wins | 2 | 0 (6 timeouts) | 3 | 2 | 1 | 8/120 |
| After: median HP left | 34% | 23% | 20% | 32% | 30% | |

Harkstone is unchanged: at 24 seeds main is already 8/120 and every ranged
hero wins (Corvin 2, Picsean 2, Vespine 1). Two longer punish windows were
tried and overshot (17/120 and above).

---

## 15. The Snake redesign (#1726, 2026-12-24)

Carmelo: make it feel like the old Snake game again, with a tail that traps
you, less pink, and openings a player can work out on a first run. This
section replaces the parts above that it names.

**What main did.** The crown ate four times in its scripted opening (the tail
was full after about 23 s) and never again; food was a flicker of an FX sprite
at the end of a leg. The tail only lashed: the hero could walk through it.

### Eat and grow
- Food is a gold fruit, on the floor from the start of the leg. Eating it
  sends a bulge down the body, and the tail grows when the bulge reaches the
  tip: 12 segments a meal in the opening, 6 after.
- **The tail grows only by eating.** The old 16-tick regrowth is gone. Cut
  hedge lies as twigs for 60 ticks, then crumbles from the tip.
- An attack cycle spends the tail down to 33 segments (once no fuse is lit
  and no ripe bud is within 16 of the cut), so every unwind in Acts I-III is a hunt: a meal at each corner until
  it is whole. Act IV still dies back and does not eat.

### The wall
- 26 or more live segments are a wall: the hero's feet cannot enter a live
  cell. The plates turn to barbed thorn when it is one and smooth green vine
  when it is not.
- It is slack while the crown is open, tangled, in its Last Bloom or roaring
  its Doom, so the hero can reach the crown, or a rose.
- A hero the tail comes down on may walk any way, lashed as ever; only
  stepping onto it from clear floor is blocked.
- The lash is unchanged (1, within 7 px of a segment). A hero stopped by the
  wall stands outside that reach, so pushing at it does not hurt.
- Bramble Creep bites only where its thorns show: the tail repaints cells as
  it passes, and used to leave a stray tile, or nothing, that still bit.
- Ways out of a coil: pop a bud (everything behind it withers), light the
  hedge, bait the lunge through it, or slip through the neck in a burst.

### The coil, bursts and the elastic neck
- The constrict runs a ring round where the hero stood (2 px a tick to the
  first corner, then 3; Act I stays at 2), up to 120 ticks, then lunges
  across it. The storm motes are cut.
- Bursts: a 12-tick wind-up, then 22 ticks at 2 px (Act III on, 3). The next
  comes after 70 ticks plus 3 for each segment short of 48.
- In a burst up to 6 neck segments pull out thin (no wall, no lash) and the
  tip holds its place; then the body catches up, a segment every 2 ticks.

### Snakelets
- `ENEMY_ROPE` in Briar's own art hatches from the live tail all fight, away
  from the hero: 1 HP, 1 damage, no bleed (§17), at most a coin. They stop for a Doom omen
  and fall with an act change. They replace the Budlings (Shadow Keep's
  Bramble Sprites). Three alive at most (Easy two).

### The three openings
Each ends in the same look and sound: the crown flashes, gold rings fly off
it, `SFX_WEAK` chimes, and the mouth gapes round a gold heart. `SFX_WEAK` now
means that and nothing else in this fight.
- **Bud:** a ripe bud pulses gold. Hits 1 and 2 crack it wider (its own tile),
  spark, and ring G5 then B5. Hit 3 bursts it. An unripe bud knocks dully.
- **Creep:** the hit that catches flares in its element's colour with a
  rising roar, and no armour clink (main played the clink over it). A gold
  front with five lit segments behind it runs to the crown, crackling higher
  as it nears.
- **Snag:** while the lane is marked, the crown looks down it. If it will hit
  its own coil, three segments there turn to crossed barbs, a rising note
  plays, and the lane's dots go gold. No mark, no snag. The crash is a noise
  burst and a shake, then the chime; the caught head struggles.

### Hazards kept, folded, cut
| hazard | now |
|---|---|
| Thorn Darts, lunge, thorn ring, Last Bloom | kept (the bullets changed in #1766) |
| Pollen Storm, roses | kept, Act III |
| Crown of Thorns | kept; the wall goes slack for it |
| Bramble Creep | Act IV only: the arena walls the hero in once the tail cannot |
| Budlings | became the snakelets |
| storm motes | cut |

### Art
Retro Diffusion `rd_core__default`, native 32x24, for the crown, shut and
open (`assets/briar/crown_*_rd.png`), quantised to the boss ramp, which is now
obsidian, emerald and gold. The 8x8 tiles are hand-made to match.

### Measured (Normal, average tier, `balance_arena`, 10 seeds a hero)

| cart | wins of 50 |
|---|---|
| main | 11 |
| redesign, no snakelets (older pilot; main 12) | 12 |
| redesign, snakelets 4 HP, cap 3 (older pilot; main 12) | 1 |
| redesign, snakelets 1 HP, cap 3 | 6, then 3 |
| the same, once an attack's spend stopped costing buds and fuses | **10** |

The wall alone does not move it. The snakelets do: at 4 HP they ate the
shots meant for the crown. The pilot now takes an opening over an add more
than 24 px away, in every row that is not marked "older pilot".

## 16. It opens by itself, and the body hurts (#1726, #1751, 2026-12-24)

- **Winded.** An attack (the constrict in Act I, the lunge after) that ends
  with the crown shut for 12 s or more leaves the snake winded: it stops,
  sighs and flashes for 30 ticks, then hangs open for 90 (Easy 135). It is the
  snag's state, so the wall is slack and no darts fly. It is asked as an attack
  ends, not every tick: the arena sits at its frame floor.
- **Lightning creeps** like the other elements: 3 ticks a segment against 8,
  and 100 ticks open, the least of any but fire. Every hero's A now opens it.
- **A touch on the hedge always costs one half-heart** and throws the hero off:
  sideways from a straight run, outward from a corner, through to the other
  side against rock. 60 i-frames, Easy 120. Before, the stage's soak (27%,
  Corvin 13%) turned most lashes into blocks, a block still gave 24 i-frames,
  and nothing moved the hero: ten seconds on the body were 21 lashes, 2 to 5
  half-hearts, and near-immunity to everything else.
- The crown's own touch stays under the soak. Unsoaked too, with 40 i-frames,
  the fight was unwinnable (`balance_arena`, skilled: 0 of 40).

Measured with `balance_arena` (stage 2, Normal, 8 seeds a hero, 40 fights a
tier):

| | main | now |
|---|---|---|
| wins: non-expert / average / skilled | 0 / 7 / 15 | 0 / 3 / 15 |
| Sauran, average and skilled | 0 of 16 | 3 of 16 |
| openings a minute, Acts I / II / III / IV | 2.9 / 5.0 / 4.4 / 2.5 | 5.0 / 5.7 / 4.9 / 3.2 |
| time shut before an opening, median / 90th percentile | 8 / 25 s | 7 / 17 s |

Boss HP and the soak did not move. The body walk (`serpent_tail_contact`) got
cheaper to pay for it: stage 2 runs at 50.1 fps on `test_perf_survey` with the
Will bar in, against 49.8 on main.

## 17. Time to read her (#1823, 2026-12-27)

Goal: an average player wins about 1 in 2 on stages 1 to 3. With a test pilot
that needs a human's time to react she stood at 17 of 80, 44 of 80 skilled. No
damage or health moved. An average player sees a mark after 21 ticks.

- **The lunge marks its lane for 36 ticks** in every act (24, and 20 in Act IV):
  21 to see it, 14 to walk out of it. Easy 40 (32). The pilot does not see the
  lane, so a person gains more from this than the table shows.
- **No thorns up close.** A needle crosses 47 px in those 21 ticks. At a hero
  within 56 px of the crown the same fan flies as petals. Needles were 26% of an
  average player's losses, half of them in the air for under 17 ticks.
- **A snakelet's bite does not bleed.** The bleed gave no warning and cost 17%,
  more than the bites. An ordinary Rope still bleeds.

160 fights on seeds never used in tuning, wins of 16 (Wolfkin / Sauran / Corvin /
Picsean / Vespine): average 5 / 12 / 6 / 8 / 3, 34 of 80, median win 3.4 min;
skilled 14 / 16 / 11 / 11 / 13, 65 of 80, 3.5 min. Easy: 80 of 80.
