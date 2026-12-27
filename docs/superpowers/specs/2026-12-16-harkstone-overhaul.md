# Harkstone overhaul: the Crystal Colossus, rebuilt (#1445)

Status: **design**. Parent #1444. Related: #1443 (tile bodies after defeat),
#579 (arena-door CONTINUE), #661 (stage 1-3 soak).

Carmelo, Dec 16: the bosses are too easy and need more phases. Take one boss
at a time, with the Reaper (Duskharrow) as the bar, and start with the
Crystal Colossus. Most bosses should be big bodies drawn with BG tiles.

The stage-1 Colossus is **HARKSTONE**. Its door card reads "IT HEARS YOUR
NAME / STONE THAT LISTENS". This design builds the whole fight on that line:
**a stone that listens.**

---

## 1. Step (a): what makes Duskharrow work

Read from `reaper_anim.c`, `boss_phase.c`, `boss_link.c`, `reaper_cast.c`
and `enemy_boss_motion.c` case 5.

1. **Every picture is a timer.** `reaper_anim_tick` picks one of six poses
   only from the countdowns the fight already runs: the teleport countdown
   `vx`, the volley timer `ai_data[1]` and the link clock. A pose is never
   decoration; it is the tell. Fold or wisp means it is about to blink. Raise
   means the link is coming. Cast means a volley is 8 ticks away.
2. **A three-beat cycle with its own UI.**
   - Warning: raise, clock 96..127.
   - Linked: clock 128..223.
   - Exposed: the rest of the cycle.

   Each beat has three layers: a pose, a HUD link icon (0/1/2) and a palette
   (6 ↔ 3). A tether of FX dots runs from the boss to the hero every 8
   ticks. The player reads the state three ways at once.
3. **The gimmick turns the player's verb against them.** While linked, the
   hero's own shots reflect (`boss_link_reflect`), and the boss's shots that
   hit the hero also hurt the boss (`boss_link_share`). The right play
   flips: stop shooting and let its fire cost it HP. It is a second way to
   deal damage, not just a pause.
4. **One special projectile with special rules.** The mortal scythe is
   aimed 16 ways at release, is dodged and never parried, and carries a
   capped heavy hit. It is visually distinct from the ordinary fan around it.
5. **Movement has a tell and an arrival.** A 16-tick fold/wisp tell, a
   blink to a fair flank (44 px or more from the hero, never into a wall),
   then a 12-tick arrival.
6. **It is never a still picture.** A 1 px hover on a 64-frame beat and a
   hem sway on a 32-frame beat.
7. **Phase changes are events.** A 40-tick stagger, every hostile shot
   cleared, a voice cue, and the HUD reset.

**What it lacks, and what Harkstone must beat:** a 32×40 OBJ body (20 OBJ,
which costs shot visibility), only two real phases (half and quarter), and a
single way to win.

## 2. Today's Harkstone, and what stays

- A 32×32 OBJ body (16 OBJ) with two poses.
- It jumps between three wells, at anchors (24,48), (96,32) and (176,72).
  - A jump every 96 ticks.
  - `SFX_TICK` and a flash at 18 ticks left.
  - A 34-tick volley lockout after landing: the punish window.
- An aimed 3-shot fan, alternating with an 8-way ring.
- The Prism Lance signature at ½ HP and again at ¼ HP.
- 220 HP: "the pattern tutorial".

**Kept exactly (owner decision):** the three wells, the 96-tick jump cycle,
the 18-tick tick warning, and the 34-tick punish window after landing. The
numbers are the same in every act. Every new attack is layered around this
rhythm and never changes it.

**Retired:** "the first Colossus is the pattern tutorial". Carmelo's
direction overrides that framing. Easy mode keeps a gentler variant (§9).
The `boss_hp(0) == 220` contract in `content/src/lib.rs` is updated in
the same PR.

---

## 3. The body: a 48×48 BG-tile stone

| | |
|---|---|
| Size | 6×6 tiles (48×48 px), 2.25× the old area. The draft said 7×7; the art pipeline read best at 48 (§11), and a smaller stone keeps wider lanes between wells. |
| Layer | VRAM bank-1 BG tiles, stamped straight to VRAM like the huge Golem. It is not in `room_tilemap`, so procgen parity is untouched. |
| Tile ids | The Golem's pool: 40..54, 9..20 and 55..63 (36 ids). Golem, Hydra and Harkstone never share an arena. |
| Symmetry | Left and right halves mirror through the X-flip attribute. The cut body has 16 unique tiles and the wreck 30 (`scripts/gen_harkstone_art.py`), which leaves room in the 36-id pool for pose blocks, the floor-ripple and spike tiles, and the empty-well socket. |
| Palettes | BG 5 is the stone ramp. BG 6 is the glow (eyes, chest prism, ears). Colour 0 of each is the arena floor shade, as for the Golem. |
| Core | The HP owner (`ENEMY_STONE_SENTINEL`, skin 0) stays at the well anchor and is never drawn as OBJ. Each well has a fixed body origin (table below) with the anchor inside the chest. |

Well footprints in tiles (cols × rows) in the 28×17 arena:

| well | anchor | body cols | body rows |
|---|---|---|---|
| A | (24,48) | 2..7 | 5..10 |
| B | (96,32) | 11..16 | 3..8 |
| C | (176,72) | 21..26 | 8..13 |

The gaps are at least 24 px (A–B cols 8..10, B–C cols 17..20), with open
floor under A and B and above C. (Below C, rows 14–15 are the wide arena's
solid inlays, as before.) A 16×16 hero can always
route around, even in Act III when all three wells are filled. An empty well
shows a small crystal socket (2×1 tiles) so its location is always readable.

**The ears are BG too.** The draft put them on OBJ. As built they are crown
tiles (`HK_EAR_ID`) whose pattern is swapped between a rest and a 1-px tilt
(`hk_ear_rest` / `hk_ear_tilt`), and they glow on BG 6. The stone itself
uses **no OBJ** (`harkstone_draw` returns its slots), which returns all 16 of
the old body's sprites to shots; `test_boss_shot_visibility` measures that.
Shards and a glint, if added later, stay within 4 OBJ.

### Animation by moving and redrawing tiles

Rules: pictures follow timers (the Duskharrow rule), and the body is never
still.

| technique | used for | cost per frame (ceiling) |
|---|---|---|
| **Tile-data swap** (re-upload ≤ 8 tile patterns into the same ids) | breathing shoulders (32-tick beat), chest prism open or closed, eyes lit or dim, head tilt when staggered | ≤ 128 B to VRAM |
| **Row streaming** (one 6-tile map row + attrs a frame) | the jump: the old well dissolves top-down into shards while the new well **grows bottom-up out of the floor**, 6 frames each, interleaved | 12 map bytes + 12 attr bytes |
| **BG-as-sprite** (Gauntlet trick) | the Act II floor ripple and the Act III spike rings are BG tiles that march tile by tile across the floor, with no OAM | ≤ 1 ripple ring segment (≤ 12 cells) a frame |
| **Palette animation** | the glow pulse, the tick-warning flash, the Act III prism sweep, the Act IV darkness | 1–2 palette writes |
| **Ear tilt** | ear tiles toward the hero (listening): a 1-tile pattern swap | 16 B |

A per-frame streaming budget (one queued job a frame, worst case one row
plus one tile-data block) keeps the "never slows down" rule.
`test_arena_frame_time` and `test_boss_dense_performance` gate it.

**The jump keeps its timing.** At `vx == 0` the entity moves exactly as now,
and the punish window starts that tick. The 7-frame bottom-up growth is
cosmetic. The core is hittable from landing, as today. During the growth,
the body's contact and shot boxes cover only the rows drawn so far, so a hero
standing at the base is never hit by art that is not there yet.

**Crush.** A hero inside the destination footprint when Harkstone lands
takes a boss touch (`2026-12-25-boss-touch.md`) and is put beside
the footprint, using the Hydra coil contact path. This is telegraphed by
**destination cracks**: from `HK_CRACK_TICKS` (56) before the jump, the top
and the bottom row of the destination well's footprint crack (§15). The
18-tick tick is unchanged. The cracks also cover the
`ARENA_CUE_MIN_WARN` (30) off-screen arrow when the destination is out of
view, since wells A and C are 152 px apart and never both on screen.

**Hero vs body.** While Harkstone lives, its box blocks the hero, through
`room_player_position_clear`, the same path as the Golem's torso.

---

## 4. Signature gimmick: it listens

Harkstone hears **noise**. The noise meter is 0..3 and lives in the ear
crystals: dark, one lit, both lit, then both lit and ringing.

| makes noise | +1 noise |
|---|---|
| a hero shot that **clanks off the armoured body** (fired outside an open window) | every 3rd clank |
| a dodge-dash | each |
| a spell cast (B) | each |

| is quiet | |
|---|---|
| shots that land in an **open window** | free |
| walking | free |
| standing behind a tuned pylon (Act II on) | free |

Noise decays by one level every 192 ticks of quiet.

**At full noise, Harkstone *answers*:**
1. Its next jump skips the cycle and goes to **the well nearest the hero**:
   it hunts the sound. The jump still uses the same 96/18/34 timing and the
   same destination cracks, so it is fair but less predictable.
2. On landing it fires the **Echo**: a fan aimed back down the hero's
   **last firing direction** (stored when the hero fires), so the hero's own
   spam comes back at them.
3. The meter resets to 0.

**Quiet pays.** A landing at noise 0 means Harkstone "didn't hear you
coming". Its core opens with a **long window: 50 ticks instead of 34**.
That is the floor plus 16. The 34-tick punish window itself stays as it is;
quiet only adds to it.

This is the Duskharrow lesson again: the gimmick reshapes what the player
does (fire only when it counts, and move instead of spraying), and the
listening is shown three ways at once:
- the ear sprites tilt toward the hero and light up;
- a soft `SFX_TICK` chime at each meter step;
- the HUD's link-icon slot shows the noise level.

---

## 5. Armour and damage

- **Outside a window:** a shot on the body clanks for 0 damage, plus noise.
  The armour reuses the Hydra coil's `HH_SHOT_COIL` shape: a box test, then
  an answer the combat branch understands.
- **Inside a window** (the punish window, a long quiet window, or a
  stagger): every shot into the body box hits the core.
- **Reflected Prism Lance** (§6, Act II): a fixed chunk of damage, about 10%
  of max HP, plus a 90-tick stagger with the core open.

Kill time is then set by window uptime, not by raw HP, which stays within
u8, at 255 or less. The playtest (§10) tunes these against the targets:
- the window lengths (never below 34);
- the reflect chunk;
- the stage HP, from 220 up to 255 at most.

---

## 6. The fight: four acts

The acts reuse the act mechanism the finale stages use (`FINALE_STAGE`, act
thresholds at ¾, ½ and ¼). Each act change is a Duskharrow-style event:
- a 40-tick stagger;
- every hostile shot cleared;
- a voice cue;
- a room shake that grows with each act.

### Act I: Listening (100–75%)

The old fight, made honest.

| attack | telegraph | notes |
|---|---|---|
| **Well jump** (kept) | destination cracks at 56 ticks; tick plus flash at 18 | 96/18/34, unchanged |
| **Shard Fan**: aimed 3-shot fan | chest-prism tile swap opens 8 ticks before; `SFX_TICK` | existing volley, now with a body tell |
| **Shard Ring**: 8-way | crown tiles flare (tile-data swap) for 12 ticks | existing alternate volley |
| **Echo** | both ears ringing (noise 3) | §4 |

The noise system is introduced here, where the rhythm is easy to learn.

### Act II: Resonance (75–50%)

**Tuning pylons and the Prism Lance.**

- Three **crystal pylons** rise from the floor between the wells, using the
  existing shootable `BGT_CRYSTAL` tile (2×2 each). One shot **tunes** a
  pylon: it glows, through a palette and attribute change. A second shot
  shatters it.
- The **Prism Lance** (the signature, now cast every other landing in Acts
  II–IV, not just at ½ and ¼):
  - Telegraph: 48 ticks, with marker dots walking the lane, as today. The
    lane is **drawn as a BG ripple line**, so the player sees the whole beam
    path before it fires.
  - If an **untuned or no pylon** is in the lane, the lance is a three-wide
    beam: 2–3 damage, as now.
  - If a **tuned pylon** is in the lane, the pylon **refracts the lance
    back into Harkstone**: the reflect chunk, a 90-tick stagger with the
    core open and a head-tilt pose. The pylon shatters, and it regrows at
    the next act or after 2 jumps.
  - The skill: stand so that a tuned pylon sits between you and Harkstone's
    landing well, while the lance is being marked.
- **Floor Ripple** (BG-as-sprite): each landing in Act II sends one ring of
  crystal-spike tiles outward from the well, one tile every 4 frames, for 5
  tiles. Contact deals 1 hit.
  - Telegraph: the ring's first cells appear as cracks for 12 ticks before
    they spike.
  - Answers: dodge-dash through it (i-frames), or stand behind a pylon, which
    stops the ring's cells behind it.
  - It is drawn entirely on BG: no OAM and no projectile slots.

### Act III: Choir (50–25%), the visual stunner

**The stunner sequence**, about 2 seconds, inside the stagger:
1. Harkstone **shatters**. Its body tiles burst into shard OBJ, with a
   room shake.
2. A **prism sweep** runs across the arena: the crystal and wall palettes
   roll through the spectrum, left to right, over 60 frames.
3. The camera pulls back across the arena (the `boss_arena` focus pull).
4. **Three Harkstones grow bottom-up out of all three wells at once.**

All three bodies are BG tiles, so this costs **zero extra OAM**. That is the
case for BG bodies.

**The rules in Act III:**

- **Only one is real**: the HP owner. The other two are **echoes** (BG
  only, with no entity).
- On every tick warning all three flash, but **only the real one's ears
  ring and tilt toward the hero** (an ear-tile swap only it gets). A player who
  is listening can tell which is real.
- All three "jump" together on the 96-tick cycle: they reshuffle, and the
  real one lands in a new well with its 34-tick window, as always.
- **Echoes attack at half rate.** Each fires the Shard Fan from its own well
  on alternate landings, using `boss_projectile_spawn` at the well point,
  under the existing boss projectile budget.
- **Shooting an echo** clanks it and adds a full noise step. Three wrong
  guesses mean an Echo answer.
- Lance plus tuned pylons still work. A refracted lance aimed at an echo
  **shatters that echo** for the rest of the cycle: the gimmick route
  thins the choir.

### Act IV: Last Word (25–0%)

Desperation, in the dark.

- The arena **goes dark**. BG palettes fade to near-black, and only the
  crystal tiles, the pylons and Harkstone's eyes and ears keep their glow.
  Hero shots flash the floor as they fly: light from noise.
- A single Harkstone again, on the same jump rhythm.
- **Name Call**, on every landing: the well's Floor Ripple **plus** a Shard
  Ring. Every other landing it casts the Prism Lance.
- The noise meter fills **twice as fast**: in the dark, it hears everything.
  The quiet long window (50 ticks) is worth the most here.
- Kill: Harkstone **cracks top-down**. Rows stream into wreck tiles (§7) in
  step with the death explosions.

---

## 7. Death: the wreck (#1443)

Harkstone uses #1443's new direction, a stylized wreck rather than a clear:
- On the kill, the body's tile **data** is re-uploaded with wreck art: a
  slumped, split stone, its crown fallen and shards scattered. The art is
  stylized, not a palette swap.
- The map is streamed row by row during the death sequence.
- The wreck is **non-colliding**, and the reward stays reachable.
- A redraw of the same arena (the Pack closing) stamps the wreck, not the
  live body. This uses the Golem's statue room flag pattern
  (`gh_statue` / `gh_statue_room`).
- Echo bodies (Act III) clear to floor on the kill. Only the real one leaves
  a wreck.

**Coordination:** lane2 owns #1443 for the Golem, Hydra, Hexa and the
far-chamber silhouette. Harkstone follows whatever wreck hook lane2 lands. If
that hook is not merged first, Harkstone ships its own wreck through the same
statue-flag path, and lane2 is told before the PR so the two do not conflict.

The `tiles_prepare_crystal_wide_arena` far-chamber silhouette already never
shows for stage 0 (`show_body` excludes `bosses_beaten % 9 == 0`). Harkstone
adds no far-chamber body.

---

## 8. Ways to win

| route | how | who it is for |
|---|---|---|
| **Rhythm** (brute force) | Learn the 96-tick cycle, pre-position at the next well, and unload in every 34-tick window. Eat the Echoes from the noise. | Aggressive players; the fallback that always works |
| **Hush** (skill) | Fire only into open windows and avoid needless dashes. Harkstone stays on its predictable cycle and opens 50-tick windows. Fewest attacks, most damage per jump. | Patient, precise players |
| **Refraction** (gimmick exploit) | From Act II, tune pylons and stand so they cover you from the lance. Each reflected lance deals a chunk plus a 90-tick open stagger, and in Act III it shatters echoes. | Players who read the arena |
| **Choir read** (Act III) | Track the ringing ears to find the real body and never waste noise on echoes. | Listeners |

The routes mix freely. A good run might be Hush in Act I, Refraction in
Acts II–III, and Rhythm in the dark of Act IV.

---

## 9. Telegraphs, every attack

| attack | lead | channels |
|---|---|---|
| Well jump | 56 ticks (cracks, §15), 18 ticks (tick, kept) | destination socket tiles, flash, `SFX_TICK`, off-screen arrow cue |
| Crush on landing | same as the jump | destination cracks outline the footprint |
| Shard Fan | 8 ticks | chest-prism open (tile swap), `SFX_TICK` |
| Shard Ring | 12 ticks | crown flare (tile swap) |
| Echo | the whole time the meter is at 3 | ringing ears, chime, HUD noise icon |
| Prism Lance | 48 ticks | marker dots along the lane, BG lane line, voice |
| Floor Ripple | 12 ticks | crack ring before spikes |
| Act change | 40-tick stagger | voice, room shake, shots cleared |
| Choir echo fire | 8 ticks | that echo's chest-prism tile swap |

No damage is unavoidable:
- every hit has a lead of at least 8 ticks;
- the crush footprint is shown 36 ticks ahead;
- the ripple can be dashed or blocked;
- the lance's lane is always narrower than the arena;
- the 16 px route-around gaps hold in every act.

The playtest bot asserts "no unavoidable hit" (§10).

**Easy:**
- damage is 1, as now;
- the noise meter fills at half rate;
- Act III has one echo, not two;
- Act IV keeps the light: no darkness, only a dimming;
- the core opens one landing in five, not seven (`HK_BREATH_EVERY_EASY`),
  and its windows last half again as long;
  - At one in seven, `test_wolfkin_boss_policy` passed only on its timing.
    A music-only change (#1433) moved the phase, and the Lua Wolfkin then
    spent 5,028 frames in the Choir at 1 HP a window, past the contract's
    3,600-frame stall limit.
- HP is 30% of Normal's (30 of 102, `HK_EASY_HP_PCT`, campaign only).
  - At full HP an Easy average-tier win took 2.4–8.3 minutes (PyBoy,
    47/50), longer than a Normal win.
  - The mGBA balance-bot contracts timed out on it: the Lua bot left it at
    42–75 HP after 7,000–12,000 frames.
  - At 40%, PyBoy won 50/50 in 1.0–3.7 minutes, but the contracts still
    ended at the margin. The relic run's kill came at frame 6,965 of 7,000,
    and Wolfkin stopped with 8 HP left.
  - The relic contract's budget is now 9,000 frames, since pickup is what
    it tests.

---

## 10. Playtest and acceptance

Runs are headless PyBoy under
`systemd-run --user --scope -p MemoryMax=6G`, with batches on rbm-train-2
(`~/quintra-runs`).

- **Targets (Normal, average tier):**
  - first-try win rate 0–10%;
  - kill time 4–8 minutes;
  - no unavoidable damage.

  Run with the existing balance-arena bots for every class, at stage-1
  entry kits.
- **Retry:** #579's arena-door CONTINUE stays, so a first-try loss is a
  retry, not a run end. This is why a 0–10% first-try rate is acceptable on
  the first Colossus.
- **Unavoidable-hit audit:** an oracle bot with perfect position, the
  existing dodge oracle extended with ripple cells and the crush footprint,
  must take 0 damage over 20 cycles in each act.
- **Route coverage:** scripted runs that win by Rhythm only, by Hush only,
  and with Refraction must each be able to finish.
- **Tests to add:** `test_harkstone.py`. It covers:
  - the footprints;
  - crush plus knockback;
  - row streaming bounded per frame;
  - noise rules;
  - the Echo direction;
  - the quiet long window;
  - pylon tune, reflect and shatter;
  - the Act III real/echo ears;
  - the Act IV darkness;
  - the wreck persisting and staying non-colliding;
  - a jump cycle of exactly 96/18/34 in every act.
- **Tests to update:** `test_crystal_pose`, `test_colossal_crystal`,
  `test_crystal_focus --stage 0`, `test_crystal_rhythm`,
  `test_colossus_signatures`, `test_boss_identity`,
  `test_boss_shot_visibility`, `test_large_boss_*`, the attract demos (if the
  stage-1 boss shows) and `boss_hp(0)`.
- **Gates:** `check_rom_layout.py`, `report_budget.py`, the SDCC checks
  (#444, #1303) and `make verify`. Code is pinned to bank 32 or higher.

### Playtest results (2026-12-16)

grokbot's ruling (on #1445): "kill time 4–8 minutes" means **one winning
attempt**, not time across retries. 3+ minutes, with every act seen in a
winning attempt, is acceptable if 4 is out of reach. The tuning below is
measured with `scripts/balance_arena.py --skills average --stages 1
--kinds boss --boss-frames 36000`, Normal, every hero.

| Build | Fights | Wins | Winning fights | Median fight |
|---|---|---|---|---|
| Old Crystal Colossus (fork point) | 30 | 26 (87%) | 20–55 s | 34 s |
| Harkstone as first built | 30 | 2 (7%) | 33–39 s | 39 s |
| **Harkstone as tuned** | 60 | 2 (3%) | 121 s, 257 s | 224 s (3.7 min) |

Most tuned fights end with the stone at 20–60% HP after 3–4 minutes, so a
full kill paces at about 4.5–5 minutes. The 121 s win is the Refraction
route (three refracted Lances); the other route-free win took 4.3 minutes.
No hero took more than 1 damage in any 2 seconds.

What the first build got wrong, from a per-source probe (`hk_hurt_src` and
the bots' hits):
- The old Crystal volley still fired under Harkstone, on every landing.
- Hero spells (`magic.c hit_body`) and the Picsean Vortex hit the body
  directly, past the armour: Sauran's Thunder took 4 HP off the shut stone
  each cast.
- A poison or burn from an open window ticked on under the armour.
- A refracted Lance's 90-tick open stagger let refraction carry a fight
  (Vespine won in 85 s).
- The bots, like any player who does not read the floor, mostly fell to
  the telegraphed attacks: Lance 37%, Ripple 29%, crush 20%.

The tuning:
- **Breath and guard landings.** One landing in `HK_BREATH_EVERY` (7) is
  a breath landing: amber cracks, and the 34/50-tick window as before. The
  others are guard landings: grey cracks (the wall palette), and the core
  stays shut. The jump timing itself (96/18/34) is unchanged. 7 is not a
  multiple of the three wells, so the open well moves round.
- **The old volley fires only on guard landings**, and its re-arm waits
  `HK_VOLLEY_SLOW` (120) more ticks.
- **Every Harkstone hit is 1** (`HK_HIT`): crush, Lance, volleys, Echo,
  fans and the Shard Ring. The Shard Ring is a guard landing's.
- **The Lance comes every `HK_LANCE_EVERY` (4) landings**, from each well
  in turn.
- **The armour turns spells and the Vortex** (`harkstone_shut`).
- **Statuses end when the stone shuts.**
- **Only a refracted Lance's stagger opens the core**, now 48 ticks (the
  doc said 90). An act change's stagger stays shut.
- **HP: the doc's cap.** `harkstone_spawn` scales the stage share by
  255/220, so Normal's 40% gives 102 (was 88). Content keeps 220, since the
  stage-to-stage HP order is validated.
- **Hit share (#661): stage 1 pays 17% of raw hits** (was 50), and Sauran
  130% of that (`SAURAN_HARK_PCT`: at 115 it won 5 of 12; at 130, 0 of 10).

### Follow-ups (#1468)

**Unavoidable-hit audit: none found.** `scripts/quintra_harkstone_oracle.py`
searches with the emulator. Every 4 frames it saves the state, replays
candidate plans for 40 frames (stand, 8 walks, 8 dodge-dashes, firing
throughout) and keeps a plan that costs no HP. Each act is held by HP for 20
landings, Normal campaign HP, with two goals:
- chasing the live stone, which meets the fans, the ring, the Echo, the
  Ripple, the Lance and the Choir;
- waiting in the next well's footprint, which meets the crush.

| | Act I | Act II | Act III | Act IV |
|---|---|---|---|---|
| Oracle hits (chase / bait) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Same goals, no search (control) | 1 / 2 | 2 / 3 | 1 / 2 | 2 / 3 |
| Threats met and dodged (chase + bait) | 19 | 52 | 43 | 59 |

The dodged threats include 49 crushes, 24 Ripples, the Lance and Shard
volleys. `test_harkstone_oracle.py` runs a short version of this audit (8
landings an act) on every build.

**Route runs: all three finish** (Normal campaign HP 102, oracle dodging).
`--route` in the same script.

| Route | Kill | Hits | Note |
|---|---|---|---|
| Hush: fire only into an open core, no dash; pylons held down | 3.4 min | 1 | an Act III shard dodgeable only by a dash |
| Refraction: tune an aligned pylon, wait beyond it | 13.3 min | 0 | 4 refracted Lances |
| Rhythm: fire constantly; pylons held down | 28.4 min | 0 | the stone answers every full meter |

Rhythm works but pays for its noise. At a full meter every answer jumps
onto the hero (the crush to dodge) and opens the short 34-tick window. This
is §4's "quiet pays", and the route is left as designed.

**Non-shot damage** went past the shut stone's armour. Each path now asks
`harkstone_shut`, and `test_harkstone_armour.py` drives each one into the
shut stone and the open core:
- Oath Miasma (hp/8) and Red Harvest (1);
- a confused hostile shot.

A splash burst (`PROJ_AUX_SPLASH`) went past it too. That is #1522, fixed
by #1550's gate in `combat_apply_player_shot_hit`, which every hit passes.

**A refraction's stagger crossing an act threshold.** If a refracted Lance's
chunk crossed an act threshold, the open stagger ran on into the act
change's: up to 88 ticks open, though an act change's stunner stays shut.
`act_begin` now ends the refraction's opening.

**Post-win descent (bosses_beaten >= 9): no change.** The descent Harkstone
has 255 HP. Average-tier heroes with stage-9 kits deal 11.8 HP a minute and
survive 92 s. The descent Briar, at the same 255 HP, takes 9.6 HP a minute
with 91 s survival. The fear that Harkstone's armour makes this fight run
very long does not hold against its descent peer. The descent as a whole is
a wall (#1523).

## 11. Art

The art goes through the sprite-eval pipeline:
- model `gpt-image-2.6-sunburst`;
- multi-candidate generation with a Claude-only judge panel;
- cute appeal weighted 3×.

Large bodies use the single-frame full-grid prompt that worked for the
Golem. The quantization is: 1 body, 2 outline, 3 highlight (glow on BG 6).

| piece | size | frames |
|---|---|---|
| Harkstone body | 48×48 (6×6, mirrored) | rest, breathe |
| Pose blocks | tile-data blocks | chest-prism open, crown flare, head tilt, eyes dim or lit |
| Ear crystals | crown BG tiles | rest, tilt |
| Wreck | 48×48 | 1 |
| Spike/ripple, socket | 8×8 BG | 2–3 tiles |

Paired pieces (the ears) generate their second pose from the first winner.
Configs and winners live in `~/projects/quintra-artifacts/boss-lane/`, and
the repo keeps only the quantized result. Until the art is judged, a
`--placeholder` generator upscales the current 32×32 Harkstone grid, as the
Golem's generator does.

## 12. Build order

1. Body stamp plus well footprints and hero blocking, still on today's
   attacks. Prove the frame budget.
2. Row-streamed jump plus destination cracks plus crush.
3. Noise meter, ears, Echo and the quiet window.
4. Acts I–IV on the act thresholds; pylons, refraction and ripple; the Choir;
   the darkness.
5. Wreck (#1443 sync).
6. Art pass, then the bot playtest and tuning, then an independent review,
   then the PR through lane1.

## 13. Punish windows, the open state, armour against a hit (#1657)

Carmelo, beta125: "I can't land a hit on the first colossus where is this
alleged weak point", and "its really hard to tell if the hit lands we need
to make it painfully obvious whether its ineffective or not". As Sauran,
walking right up to the stone cost nothing.

### Windows

The stone lands every 96 ticks. It opened on one landing in 7, for 34 ticks
(loud) or 50 (quiet): about 6% of the fight, and too short to see the crack,
move and land a volley.

| | before | #1657 |
|---|---|---|
| landings that open, Normal | 1 in 7 | 1 in 3 (as Boss Rush, #1642) |
| landings that open, Easy | 1 in 5 | 1 in 2 (windows half again as long, capped at `HK_EASY_WINDOW_MAX` 112 so they end inside the hold) |
| loud window (`HK_PUNISH_TICKS`) | 34 | 90 (1.5 s) |
| quiet window (`HK_QUIET_TICKS`) | 50 | 110 (1.8 s) |
| stone held in the well after an opening landing | 0 | `HK_BREATH_HOLD` 24 |

The hold keeps the next jump from cutting a window short: an opening landing
waits 96 + 24 ticks before the next jump.

### The open state reads

- The landing that opens it plays the weak point's crystal ping (`SFX_WEAK`)
  and throws a bright burst at the core, on top of the visor and prism glow.
  Not in the Choir (Act III): there they would mark the real stone among
  its echoes.
- The glow burns steady while it is open, and blinks off and on in the last
  `HK_CLOSE_WARN` (24) ticks: it is about to shut.

### Armour against a hit

The two must never be mistaken for each other.

| | the shut stone turns it | the open core takes it |
|---|---|---|
| sound | `sfx_play_armour`: a thin falling metallic ting over bright 7-bit noise (a ricochet) | `sfx_play_boss_hit`: a low falling thump under a long, heavy crunch |
| spark | at the stone, and a second flung back the way the shot came | the impact burst |
| body | no flash | white flash (7 ticks) |
| world | no hit-stop | 2 ticks of hit-stop |
| boss bar | still | jolts 2 px, twice |

Both sounds are banked (`src/audio/sfx_impact.c`, bank 55), so `sfx.c` and
its enum are untouched (#1658 adds `SFX_BLOCK` there). Their CH1 half plays
at most once per 24 frames and claims CH1 for 6, and never under a melody
lock: CH1 is the melody's, and a held volley clanks several times a second.

Scope:
- The ricochet is the armour sound for every body that goes through the
  coil catch (`hydra_huge_coil_hit`: Harkstone's shut stone and the Hydra's
  coil) and for spells on a shut body (`magic.c`).
- A shot the colossus guard refuses (`colossus_guard.c`, a rate meter) keeps
  the quiet `SFX_TICK`: it refuses a volley's later shots into an OPEN core,
  which must never sound shut.
- The impact sound, the 7-tick flash and the second beat of hit-stop are
  Harkstone's. The other giants keep `SFX_HIT`, a 4-tick flash and one beat:
  a 7-tick flash would mask their volley tell (`enemy_ai.c` arms it at flash
  0), and their fights were tuned on one beat. The bar jolt is every
  Colossus's.

### Contact

`harkstone_contact()` returned 0. The shut stone now bites a hero pressed to
its left, right or back face: half a hit and a shove, as any Colossus body.
The open stone does not: that is the moment to close in. The hero's box is
x − 1..x + 17, y + 9..y + 17; measured against where the stone's tiles stop
the hero, it overlaps by 1 px pressed and misses at 2 px off.

The front does not bite. y + 9 is every Colossus's hurtbox top (the hero's
lower body, `large_boss.c`), and pressed to the front the hero's feet stop
at the stone's base. That is where a hero fights the stone from, and below
the third well, by the room's bottom wall, it is the only floor: with
y + 7 the oracle (`test_harkstone_oracle`) took an unavoidable hit there in
Act IV.

`test_harkstone_feedback` walks the hero into all four faces (well 1: left,
right, bottom; well 0: top; well 2 stands against the room's right wall).
It checks contact on the shut sides and back, never the front, the open
stone or 2 px off, that 16 touches cost HP (a half hit at the stage-1 share
mostly soaks to 0), and that a Wolfkin stab and a Corvin shot fired pressed
to each face land on the open core.

### HP and the hit share

The wider windows land about twice the hits a minute: at the old 102 HP and
17% share the stage-1 arena (8 seeds a hero) went from 2/40 average-tier
wins (median 2.8 min) to 40/40 with no deaths (1.2 min). The campaign stone
now keeps `HK_HP_NORMAL` 255 (the u8 cap) and Easy 15% of it (38 HP).
Stage-1 arena, campaign Normal, 255 HP, front exempt:

| share | average wins | skilled wins | median win |
|---|---|---|---|
| 17 | 6/40 (Wolfkin 1, Sauran 2, Corvin 1, Picsean 2) | 14/40 (all five) | 2.1 min |
| 18 | 6/40 (Sauran, Corvin 3, Picsean, Vespine) | 7/40 | 1.9 min |
| **19 (shipped)** | **4/40 (Wolfkin, Corvin, Picsean 2)** | **5/40 (four heroes)** | **1.8 min** |
| 20 | 2/40 | 1/40 (skilled below average: the cliff) | 2.0 min |
| 25 | 0/40 | 1/40 | — |

With the front biting (the `y + 7` box), 30 and 45 lost all 80 fights in
about a minute: the bot fights from below the stone.

19 is the highest share in the 0-10% average-tier band (addendum 1: raise
17) where the skilled tier still wins at least as often as the average one.
Per-class stage-1 shares: Wolfkin 19, Sauran 24 (130%), Corvin 11 (3/4,
then 80%), Picsean 19, Vespine 14 (3/4).

Follow-up: the median win (1.8 min) is under the 3.5-6 min bar, and HP is
at the u8 cap. Length needs phase HP (an act refill, as Duskharrow's 80) or
shorter windows, never more damage to the hero.

### Contact costs a half-heart, and the numbers that follow

Touching the fully formed, closed stone on any face costs one half-heart
immediately, with normal knockback and recovery. It leaves the fractional
damage carry for projectiles unchanged. The shield and other existing
guards still protect the hero. The hero can approach the open core or a
staggered stone for melee. Choir echoes do not reveal the real stone
through contact.

The third well leaves a single row of floor below the stone. A hero can
move along that row to escape. Pressing up into the closed stone costs
the same half-heart as walking into any other face.

That rule changes the fight more than the HP does. Stage-1 arena, campaign
Normal, 12 seeds a hero. The pilot does not know the shut stone bites and
leans on it (about 80% of its damage), so every ROM here was played with one
human rule added: stay about 5 px off the shut stone and back out as the
window closes. Without the rule the arena under-reports this boss.

| build | average wins | median win | Wolfkin, Sauran, Corvin, Picsean, Vespine | skilled wins |
|---|---|---|---|---|
| 255 HP, share 19, no front contact (#1666) | 20/60 | 3.2 min | 0, 9, 2, 1, 8 | 25/60 |
| 102 HP, share 17 (beta126's) | 53/60 | 1.7 min | 11, 12, 9, 12, 9 | 58/60 |
| 150 HP, share 19 | 31/60 | 2.2 min | 3, 11, 6, 7, 4 | 35/60 |
| 180 HP, share 19 | 17/60 | 2.3 min | 0, 8, 5, 2, 2 | 26/60 |
| 170 HP, share 19, one opening in 4, Wolfkin 70% (shipped) | 19/60 | 2.6 min | 3, 4, 5, 5, 2 | 27/60 |

255 HP with the new contact won 1 of 30. One opening in 4 also moves the
opening round the room: at one in 3 the stone, which steps its three wells in
turn, opened at the same well every time. The median win is still under 3
minutes. The first Colossus is deliberately easier than the 0-10% band.

## 14. The bullet kit's curtains (#1766)

The old Crystal volley under the stone is gone: its timer (`HK_VOLLEY_SLOW`)
was cut off by most jumps. Every guard landing now brings one curtain, see
`2026-12-25-bullet-kit.md`. The shared pilot also learned the rule of section
13: it stays about 5 px off the shut stone (`_harkstone` in
`quintra_pyboy_env.py`). Without it the arena won 0 of 160 fights.

## 15. The landing can be left on sight (#1823)

In 120 traced fights (stage-1 arena, five heroes, a pilot that reacts like a
person) the landing was the largest single cost: 40% of the health an average
player lost, 19 of 47 killing blows. 88% of the heroes it hit had less than
16 px left to walk. The cracks showed for 36 ticks, an average player reacts
after 21, and the longest way off a landing spot takes the slowest hero about
34 more.

- **The cracks show for 56 ticks,** the shortest warning that lets the slowest
  hero leave every spot of every well on sight. At 52, 18 of the test's spots
  still cost health; at 36, 92.
- **They frame the spot:** its top row and its bottom row. The bottom row
  alone read as a bar, and a hero just above it stood in the middle of the
  landing.
- **Act III keeps no cracks.** The Choir stands in every well, and cracks would
  give the real stone away.
- **`HK_CLOSE_WARN` stays 24.** 32 was tried and changed nothing (average 33
  wins of 80, then 30; skilled 30 of 40, then 26). The shut stone already
  waits `BOSS_TOUCH_ARM` (48) ticks before it hurts, so the blink was never the
  short part.
- **190 health on Normal, was 170.** With the fair landing alone the average
  player won 51 fights of 80 where main won 42; with 190 they win 43, and the
  median win goes from 2.3 to 2.8 minutes. Easy's share drops from 22% to 19%
  so that it does not get harder: 36 health, was 37. Boss Rush has its own.
