# Bogheart: the stage-5 Colossus, rebuilt (#1575)

Status: **design**. Parent #1444. Related: #1443 (tile bodies after
defeat), #579 (arena-door CONTINUE), #1481 (the ranged-hero spread),
#1354 / #1095 (the Mire's hit share and per-hero cuts).

The stage-5 Colossus (Toxic Mire) is **Bogheart**, in code still the
"Mire Heart": a 32x48 OBJ sprite (4x6) on the generic boss path. It
pulses toward the hero and back, casts floor roots in an X or a plus
(`mire_roots.c`), drops the miasma ring on the hero (`boss_phase.c`
`mire_ring_tick`), and has one signature, the Miasma Bloom spiral. It
has no acts, no arena of its own and no wreck, and nothing about the
fight is a heart.

This overhaul makes it **a heart**: a colossal, half-sunk swamp heart in
BG tiles, crusted in peat bark, beating. It is fed through veins in the
floor by **sap bladders** around the arena, and the fight is about its
heartbeat. The card keeps the name BOGHEART; its epithet becomes "THE
ROOTED HEART".

As with the Kiln King and the Frost Wyrm, every act has **a close route
and a ranged route** from day one, and the pilots' view of both is part
of the build (§11).

---

## 1. The bar

Duskharrow's lessons are in the Harkstone doc (§1). This design leans on:

- **Every picture is a timer.** The heart's beat is the fight's clock:
  swell (systole) is the tell, the thump is the hit, the slack after it
  (diastole) is the opening. The player learns the rhythm, and the rhythm
  speeds up by act.
- **The gimmick turns the player's verb.** Each beat pumps sap down the
  veins to the bladders. Left alone, a ripe bladder heals the heart; shot,
  it bursts and the bark over it splits. Ignoring the gimmick costs HP
  back; playing it opens the heart.
- **One special hazard per act**, each marked before it lands.
- **Phase changes are events:** a stop, shots cleared, a voice cue, and a
  visible change to the body.

From the Kiln King and the Frost Wyrm:
- Give the ranged heroes their own window, not a share of the melee one.
- A window that opens far from the hero needs about 3 s.
- Floor marks rebuild from `room_floor_cell`, never from a VRAM copy (the
  stack is at its floor).
- A u8 HP of 255 is not enough for 3-8 minutes by itself: plan phase HP
  from the start (the Wyrm's `WY_PHASE_HP`), and run the full PyBoy suite
  before every push (HP-writing fixtures see the refill).

## 2. Today's fight, and what stays

Today (survey, main 9941a76fe):
- `procgen.c` skin 4, HP share 45.
- `enemy_boss_motion.c` case 4: the 48-tick pulse out and crush in.
- `mire_roots.c`: the floor-root cast (X or plus veins, 48-tick windup,
  `hurt(2)`), drawn in the nine Colossus BG slots.
- `boss_phase.c` `mire_ring_tick`: the miasma ring on the hero (32 ticks
  of warning, `hurt(2)` in the ring band, four wave shots).
- `colossus_signature.c` case 4: the Miasma Bloom spiral at ½ and ¼.
- `large_boss.c`: the 4x6 OBJ heart and its root-windup pulse.
- `fight_relief.c`: hit share 40; Picsean 80, Sauran 90.

What stays:
- The arena, the arena-door CONTINUE save, the card name and Boss Rush
  slot 5.
- **The floor-root cast**, kept as Act I's attack: it is warned, readable
  and on theme. Its cells become the heart's own veins (§4).
- **The miasma ring**, kept for Acts II and IV, moved onto the beat.
- The Mire's per-hero cuts (Picsean, Sauran) as a starting point,
  retuned in playtest.

What goes:
- The pulse-and-crush motion (the heart is rooted and never walks).
- The Miasma Bloom signature (Bogheart opts out of the signature and of
  the generic `area_tick`, as Briar and the Wyrm do; it calls the ring
  itself).
- The OBJ heart; `large_boss.c` stops drawing skin 4.

## 3. Bogheart

- **Body:** 80x56 px of BG tiles (10x7) on the arena's north half: a
  swollen heart, crusted in peat bark, sunk to its middle in a black bog
  pool, with root-veins running from its base. Bank-1 tiles, palettes 5
  and 6, uploaded per fight like the Kiln's and the Wyrm's.
- **The heart beats.** Two body poses swap in its centre block: swollen
  and slack. The thump is a sound, a one-tile body shake and a ring of
  sludge at its foot.
- **The valve:** a mouth-like valve on the heart's front, at the bottom
  of the body. It opens on the slack after each beat and shows the glowing
  core behind it.
- **Weak point:** the **core**, only while the valve is open or the bark
  is split (§4, the gasp). The bark is armour: shots clink.
- **Contact:** the body is a wall. The thump's sludge ring hurts at the
  heart's foot (one tile out from the body's front row), and pushes the
  hero clear.
- **Anchor:** the Colossus entity sits on the core and stays
  `EF_ON_SCREEN`; `bog_shut` turns every damage path away (shots, blades,
  splash, magic, the vortex, Will MAX, the hookshot) while the core is
  covered, as `wyrm_shut` does.

### The veins and the bladders (the gimmick)

- **Veins:** lines of BG vein tiles on the floor, from the heart's base
  to each bladder. Walkable; shots pass over them. On each beat a pulse of
  light runs down every live vein, one tile a frame-step, so the player
  sees the sap travel.
- **Bladders:** 2x2 BG bulbs on the floor at the end of each vein. Each
  pulse that reaches a bladder swells it one stage (three stages). A full
  bladder is **ripe**: it glows for about 3 s.
  - **Burst it** (any hit: shot, blade, magic) while ripe: it pops in a
    small ring of spores, its vein withers (grey dead tiles), and the bark
    over that side of the heart splits (a body tile swap).
  - **Leave it:** when its glow runs out it drains back up the vein, and
    the heart heals (`BOG_HEAL`, tuned in playtest) and swells for one
    beat.
  - A bladder that is not ripe takes no hit (it is stiff).
- **The gasp:** when every live bladder of the act has burst, the heart
  gasps. Its bark falls open and the core is exposed for about 4 s,
  wide, from every side. Then the bladders regrow (the act's count) and
  the bark closes.
- The bursting spores hurt only on the bladder's own 2x2 plus one tile
  (marked by the ripe glow), so a ranged hero pops them safely, and a
  melee hero pops them with a dodge-dash or eats a hit.

## 4. Acts

Four acts at ¾, ½ and ¼ (`FOUR_ACTS` gains skin 4). Every act change is
an event: the heart stops for a beat, the floor shots clear, the voice
cue plays, and the next act's body change shows.

### Act I: the slow pulse (full to ¾)

- Beat every ~2.0 s. Two bladders (west, east).
- The valve opens on every slack (about 0.7 s).
- **Attack: the floor-root cast**, every fourth beat, as today (48-tick
  windup, X or plus). Its cells now spread from the heart's base, so the
  roots read as the heart reaching out.

### Act II: spore bloom (¾ to ½)

- Beat every ~1.7 s. Three bladders.
- **Attack: spore bombs.** A ripe bladder that is not burst lobs a spore
  bomb onto the hero's tile before it drains: a shadow marks the landing
  for 40 ticks (the Wyrm's icicle mark).
- **The miasma ring** on the hero every third beat (today's ring, on the
  beat).

### Act III: the mire rises (½ to ¼): the visual-stunner moment

- On entry the heart heaves and the bog **rises**: from its pool,
  sludge pours out across the floor in waves, rows of bog tiles flooding
  outward from the heart (marked by bubbles for 40 ticks before each
  wave), leaving islands. The flood is the Kiln's warned-pool slots
  re-skinned as bog (`cinder_fire_add` family: 8 slots), so standing in
  bog hurts on the same terms as the Kiln's lava.
- Beat every ~1.5 s. Four bladders, one on each island.
- The flood recedes after ~10 s and rises again in another pattern.
- The roots keep casting every fourth beat.

### Act IV: the racing heart (¼ to 0)

- The heart **tears loose**: its roots rip up out of the floor (the veins
  retract into its base, a tile at a time), the bark sloughs off, and it
  heaves up one tile row, raw and pulsing.
- No bladders. The core is open on every slack, but the beat is fast
  (~1.0 s), each thump throws a double sludge ring, and every second beat
  the miasma ring lands on the hero.
- This is the sprint to the end: short windows, often.

## 5. Ways to win

1. **Close (the valve):** stand at the heart's foot, step out on the
   swell (the thump hurts at the foot), and step in on the slack to hit
   the core through the open valve. Small damage per window, many
   windows. Melee does the most here.
2. **Ranged (the bladders):** pop the ripe bladders from range as the
   pulses arrive, then shoot the core in the gasp. Fewer, much larger
   windows. Corvin, Picsean and Vespine do the most here.
3. **Both:** a skilled hero runs bladders and valves together; the gasp
   and the valve stack.
4. **Brute force fails by design:** a hero who never bursts a bladder
   faces a heart that heals each time one drains. It can still be won
   through the valve, slowly, which is the average route's floor.

## 6. Telegraphs

| Threat | Tell | Time |
|---|---|---|
| Thump (sludge ring at the foot) | The heart swells (pose swap) + rising throb sound | ~30 ticks (I), ~20 (IV) |
| Floor roots | Today's anchored windup: the lobes pulse, root cells drawn dim | 48 ticks |
| Bladder spores | The ripe glow (it only bursts when hit) | while ripe |
| Spore bomb | Shadow on the landing tile | 40 ticks |
| Miasma ring | Today's 8-point marker ring around the hero | 32 ticks |
| Flood wave | Bubbles on the tiles about to flood | 40 ticks |
| Heal | The bladder's glow fades, the sap runs back up the vein | ~1 s |

Easy: every tell 1.5× longer, as on the Kiln and the Wyrm.

## 7. The visual-stunner moment

Act III's rising mire: the heart heaves, the screen shakes, and the
black bog pours out across the arena in waves, tile rows flooding
outward from the heart, leaving islands with a bladder on each. Act IV
then tears the roots out of the floor and lifts the raw heart a row.

## 8. The body: BG tiles

- 10x7 cells, drawn straight to VRAM (never into `room_tilemap`), as the
  Kiln and the Wyrm are. Transparent cells show `room_floor_cell`.
- Beat poses are tile swaps inside the heart's 4x4 centre block (swollen,
  slack, valve open, gasp, raw).
- Veins and bladders: floor-layer BG cells stamped over `room_floor_cell`
  and restored from it. The roots' existing cell tables (`mire_cell_*` in
  `boss_overlay`) are the precedent.
- WRAM: under 64 bytes of state. No floor copies.
- Bank: a new `src/game/bogheart.c` in bank 54 (the Kiln has 52, the
  Wyrm 53).

## 9. The wreck

The heart stops and dries: a split, shrivelled husk of grey peat, its
valve hanging open, its veins dead grey lines on the floor, the bog under
it drained to cracked mud. It is its own tile set (not a palette swap,
not cleared to floor). It survives the Pack and a room redraw, and it is
cleared when a new live fight starts (the Kiln's review fix).

## 10. HP, soak and Easy

- **HP:** 255 on Normal (set by `bog_spawn`, outside Boss Rush), with
  **phase HP** at each new act from the start (the Wyrm's rule; the
  amount is tuned in playtest).
- **Heal:** each drained bladder heals `BOG_HEAL` (Normal only).
- **Soak:** stage index 4's share starts at 40 (today's), retuned to the
  target. The share is a cliff; measure it in steps (the Wyrm's 10 / 16 /
  19 / 22 sweep).
- **Easy:** 30% of the HP, applied at spawn; tells 1.5× longer; no heal;
  no Act IV double ring.
- **Boss Rush** keeps its own scaling (80%).

## 11. The bot, and playtest

- PyBoy pilot (`quintra_pyboy_env.py` observe): expose the beat state
  (swell or slack), the valve and the gasp, the core's spot, and each
  bladder's spot and ripeness. Precedent: `kiln_target`, `wyrm_target`.
- Lua bot: step out of the foot ring on the swell; hit the core on the
  slack; shoot ripe bladders in range; stand on islands in Act III; step
  off spore-bomb marks.
- Targets: 0–10% average-tier first-try wins; the median average-tier
  win in 3–8 min showing all four acts; no unavoidable damage; every hero
  wins at the skilled tier.
- Gates: the mGBA contracts, Easy included; the full PyBoy suite before
  every push.

## 12. Art (budget under $6, GPT Image only, no Gemini)

- The sprite-eval pipeline with gpt-image-2.6-sunburst, a multi-candidate
  judge loop, cute over accurate:
  1. the heart sheet: swollen, slack, valve open, gasp (bark split, core
     out), raw (Act IV);
  2. the floor sheet: bladder in three swell stages, ripe, burst; vein
     tiles live, pulsing and dead; bog tiles;
  3. the wreck: the dried husk on cracked mud.
- Cute over accurate: a round, plump heart with a sleepy face in the
  bark, mossy greens and peat browns, a pink-violet core glow.
- Quantised to 2 CGB palettes of 4 colours by a `gen_*_tiles.py`, as the
  Kiln's and the Wyrm's were.
- Stop and ask grokbot before passing $6.

## 13. Build order

1. Module skeleton: spawn, reset, tick, fall, repaint; opt out of the
   signature and of `area_tick`; join `FOUR_ACTS`. The OBJ heart no
   longer draws.
2. Art and the tile generator.
3. Body drawing and the beat; the valve; contact and the foot ring.
4. Armour on every hit path (`bog_shut`).
5. Veins, bladders, burst, drain and heal, the gasp.
6. Acts II–IV: spore bombs and the ring; the flood; the tear-loose.
7. Wreck.
8. Pilots; tests (`test_bogheart.py`); retired Mire Heart tests
   re-pinned.
9. Balance (PyBoy, rbm-train-2), contracts, the full suite, review, PR.

## 14. As built (playtest changes)

- **No floor-root cast.** The bot and the first PyBoy reads showed the old
  X/plus root lines sprawling over the veins and bladders, and they were the
  largest damage source after the thump. The thump, spores, bladders and
  flood carry the fight; `mire_roots_service` is not called for Bogheart
  (`mire_roots.c` still skips the heart's box if a cast is ever started).
- **No burst splash.** A melee hero must stand next to a bladder to burst
  it, so a splash there was unavoidable damage. The burst keeps its FX.
- **`BOG_HEAL` 4** (from 6): ranged heroes lose the race to the east
  bladder more often than melee, and paid the heal for it.
- **The heart sits on row 2** (`BOG_TY` 2). The arrival label restreams map
  row 1 from the room tiles when it finishes, which erased the top row.
  The east and west bladders and their veins moved down a row with it.
- **Melee bursts bladders too**: swings reach `bog_shot` through the huge
  body path, so the bladder route is open to every hero.
- **Pilots** (`bog_action`, `bog_combat_keys`): wait below the ring, step
  in under the valve while it is open, leave the ring on the swell, burst
  ripe bladders crossing below the ring. `will_max_lane` holds while the
  valve is shut: the bark turns a MAX and keeps the level banked, and the
  repeated MAX beat walked the hero into every thump.
- **A burst costs the heart 3 HP** (`BOG_BURST_DMG`): the bladder route is
  a second way to win, so it must move the bar, not only open the gasp.
- **The drains give back at most `BOG_ACT_HEAL` (32) each act.** Uncapped,
  Act III's four bladders healed about what a hero dealt (one trace: 358
  healed against 375 dealt) and the fight stalled at the 50% line. Past the
  cap a drain still drops its bomb: a missed bladder costs time, not the
  fight.
- **Phase HP** (`BOG_PHASE_HP`) is the length knob, per the boss-length
  rule: never more damage to the hero.
- **Flood pools stay off the heart and the valve's approach.** Pattern 0's
  two north pools painted over the heart's bottom row and then sat on the
  valve's waiting line; they take the south corners. The pilots now see
  the pools as hazards (the Kiln's brands, which only the Kiln exposed).
- **Spore bombs land on the hero's tile** for a single bomb too (it fell
  20 px aside, so a hero who stood still was never hit). The pilots step
  off a mark the walkable way that ends farthest from every mark, never
  into a wall or up into the bark.
- **Per-hero shares** (`fight_relief.c`): Sauran pays 140% of the stage
  share (40), Corvin 115% of his, Wolfkin and Vespine keep 60%, Picsean
  takes it plain. The swing is steep (a 60/130 swap flipped Wolfkin and Vespine from
  1 of 16 to 9 and 12 of 16 wins); see the balance record on #1575.
- **Easy's half-again timers clamp** at 255 (a 180-tick ripe glow wrapped
  to 14, the flood's 260-tick pools to 4).

## 15. Bar v2 retrofit (#1639)

Bogheart gains the boss bar v2 pieces (`2026-12-19-boss-bar-v2.md`) on the
shared systems, so its doom looks and kills like the other Colossi's.

- **Swallow, the Doom Strike** (`boss_doom.c`). Once each in Acts II, III
  and IV, on the act's third beat (`BOG_DOOM_BEAT`), never within
  `BOG_DOOM_GAP` (1200 ticks, 20 s) of the last. The omen is the shared 150
  frames (Easy 210): the heart holds its swell and flushes, and the beat,
  spores, Act III flood, bog water and leeches all stop or clear at its
  start. The safe cells are three 4×4 root islands (`bog_isle_x/y`: west,
  east and south bladder islands, never the heart's foot);
  `test_bog_swallow.py` walks from every feet cell (rows 2..15) and the
  worst walk is 64 px, well inside the omen.
  - **The answer: burst two veins.** The omen ripens the west and east
    bladders. Two bursts during the omen cancel it (`boss_doom_cancel`)
    and the bog drains: every bladder left dies, so none is ripe in the
    gasp, and the heart gasps. In Act IV, which has no gasp art, the heart
    holds its beat wide open for the full gasp window instead.
  - **Struck or spared**, the heart lies open for 60 ticks. The restore job
    writes `room_floor_cell` over the islands, so `doom_done` redraws the
    act's bladders and veins (and a Pack screen during the omen redraws
    the ripe pair before the doom repaint).
- **Bog water** (`boss_floor.c`, `BF_WATER`). In Acts I–II, on every
  fourth beat, one vein's run (`water_x/y/w/h`) turns to bog water: warned
  40 ticks, live 120. It slows and stings once a second through the shared
  soak. `bog_water_t` redraws the veins two ticks after the patch's
  unstamp; a burst or end-of-gasp vein redraw repaints the live patch on
  top. A vein patch can touch a root island's edge, which is safe because
  the water clears at an omen's start and never runs during one.
- **Bog leeches** (`ENEMY_GLOAM_LEECH`). In Acts II–III a drained bladder
  raises a leech beside its island, never in an omen and never within
  32 px of the hero. They clear at an omen's start, at Act IV and on the
  kill. **Two an act** (`BOG_LEECHES`), not two alive: a leech per drain
  gave the hero about 20 kills a fight, and the kill hooks (Vampiric
  Sigil heals, Will XP) took the average tier from 5 to 17 wins of 40
  (stage-5 arena A/B, 8 seeds a hero). They carry the puzzle-spawn tag,
  so a kill leaves a coin at most, never a heart.
  - **Deviation from #1639:** the leech keeps its own status, a curse
    (QSTATUS_CURSE), not the issue's slow. It also keeps its own red palette
    and frames.
- **Pilot:** the generic doom shelter (#1621) answers Swallow. The bog-water
  floor read joins the per-fight list once #1627 lands.
- **Balance** (since changed: §16): `BOG_PHASE_HP` 85 → 120, the length knob (never hero
  damage). Stage-5 arena, 8 seeds a hero, two leeches an act:
  phase 85 gave average 10/40 wins (median 5.4 min), 110 gave 5/40, 120
  gives **2/40 (median 6.6 min) and skilled 6/40 across four heroes**, and
  130 cut skilled to 2/40. Main before the retrofit: average 3/40, skilled
  12/40.

## The bullet kit's curtains (#1766)

The heart also pumps bullets now, as its valve shuts: see
`2026-12-25-bullet-kit.md`. The spore marks, the flood, the bog water and
Swallow are unchanged, and so is `BOG_PHASE_HP` (120).

The win counts above came from a pilot blind to spore marks, which were nine of
its ten hits. It sees them now (`_bog_spores`), and wins this fight without the
curtains 35 times in 40 at the average tier.

## 16. Phase HP 90 (#1823)

`BOG_PHASE_HP` 120 → 90, for the fight's length only. Attacks, timings and
damage are unchanged. `balance_arena.py`, stage 5 boss, Normal, seeds 17-32 for
each of the five heroes (80 fights a tier and build, the same seeds each time),
20 minutes allowed, with the finished pilot (#1864, #1865):

| Build | Skilled wins | Median | Over 8 min | Longest | Average wins | Median | Over 8 min |
|---|---|---|---|---|---|---|---|
| phase HP 120 | 76 | 6.9 min | 19 | 10.9 min | 42 | 7.2 min | 15 |
| phase HP 105 | 78 | 6.4 min | 16 | 10.4 min | 49 | 7.0 min | 16 |
| **phase HP 90** | 79 | 6.2 min | **5** | 9.2 min | 49 | 6.8 min | 14 |
| valve 6 ticks longer | 80 | 6.5 min | 11 | 11.8 min | 44 | 6.0 min | 11 |
| valve 12 ticks longer | 76 | 5.7 min | 10 | 8.8 min | 55 | 6.8 min | 13 |

Fight by fight, 90 took 18 skilled wins off the over-8 list and added 4 (sign
test p = 0.004); no other build moved it as clearly. Its 7 extra average wins
are within chance (18 gained, 11 lost, p = 0.27). Twelve more ticks of valve did
raise average wins (p = 0.02). No fight hit the limit.

Average-tier wins still run long at 90, mostly Vespine's and Sauran's. How hard
the fight should be is a separate question, left to the nine-boss table and to
playing it.

## 17. A curtain on every beat (#1823)

With a pilot that sees what a player sees, and reacts as late, Bogheart was the
easiest of the nine. Two changes, **in the campaign on Normal only**. Easy, Boss
Rush and the post-win descent keep what they had.

- **The curtain comes on every beat, not every other one** (`curtain()` in
  `bogheart.c`). The bullets, their speed, their damage and every warning are
  as before, and none comes while the valve is open or in Swallow's omen. A
  hero-sized box still walks through every volley (`test_bogheart_curtain.py`).
- **Each hero has a share of the hit for it** (`BOG_NORMAL` in
  `fight_relief.c`). The old shares were set with a pilot blind to spores.

| Share of a hit | Wolfkin | Sauran | Corvin | Picsean | Vespine |
|---|---|---|---|---|---|
| before, and still on Easy and in Boss Rush | 24% | 56% | 34% | 40% | 18% |
| Normal now | 22% | 43% | 34% | 60% | 15% |

**Why both.** Average-tier wins of 16, the same 16 seeds for each build:

| Build | Wolfkin | Sauran | Corvin | Picsean | Vespine | All |
|---|---|---|---|---|---|---|
| every other beat (before) | 16 | 8 | 16 | 16 | 16 | 72 of 80 |
| every beat, old shares | 2 | 0 | 9 | 16 | 0 | 27 of 80 |
| every beat, new shares | 5 | 5 | 9 | 8 | 5 | 32 of 80 |

Two beats in three left 58 of 80. Every beat alone has the right total, but it
shuts out the heroes who fight at the heart's foot and never troubles Picsean,
who stands back and heals. Curtain bullets were two thirds of the health lost
before and are four fifths now; Acts III and IV take the most.

**Confirmed on fresh seeds** (201-216, never used in tuning; `balance_arena`'s
frozen pilot of Dec 27; 20 minutes allowed, no fight hit it). Wins of 16:

| Tier | Build | Wolfkin | Sauran | Corvin | Picsean | Vespine | All | Median win | Longest |
|---|---|---|---|---|---|---|---|---|---|
| average | before | 16 | 13 | 16 | 16 | 16 | 77 of 80 | 4.9 min | 7.5 min |
| average | now | 7 | 3 | 10 | 7 | 4 | **31 of 80** | 5.1 min | 7.4 min |
| skilled | before | 16 | 16 | 16 | 16 | 16 | 80 of 80 | 4.4 min | 6.1 min |
| skilled | now | 15 | 15 | 16 | 16 | 16 | **78 of 80** | 5.0 min | 7.5 min |

Easy, 80 fights a build, nonexpert and average: 80 of 80 before and now, at the
same health lost a minute. Undrawn bullet-frames: 0.7% at most in any act, 0.6%
before; at most 9 sprites on a line.

The goal is provisional: about 1 average win in 3. Skilled stays easy; the
curtain does not separate the two tiers further.
