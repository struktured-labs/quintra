# Hexa Dragmar, the epic rework (#1300): step 0, budgets and baseline

Status: step 0 of the plan on #1300 (lane 5). This file fixes the hard
budgets every later step is built to, and records the difficulty baseline
that every later step is measured against. All numbers were measured on the
cart or read from the code at main 9ec808e68 (after #1311).

**In short:**
- Today's Hexa is a one-screen fight that a stage-9 hero kills in 20 to
  50 seconds. The target is a long, learned fight over a 248x248 sanctum.
- The art budget is about 180 BG tiles and 4 BG palettes, plus whatever
  the limbs free when they move from sprites to the BG.
- Already done: a death in the sanctum is now a checkpoint (#1332), and
  two bugs that wiped the carapace are fixed (#1334).

## 1. What the sanctum uses today (measured)

Probe: `qualified_sanctum()` plus a 3000-frame scripted fight; the BG map,
window map and OAM were read every frame.

| Resource | In use | Notes |
|---|---|---|
| LCDC | 0xE3 | BG/window tile data in 8800 mode; window HUD at WY 136, two rows |
| BG tiles (map) | bank 0: 1, 2 (floor, wall); bank 1: 40-52, 55 (carapace) | the carapace art is 16 tiles at bank-1 40..55 |
| Window tiles | bank 0: 0, 4, 7-9, 13, 27 and more (HUD); bank 1: 126, 127 (B box) | the full HUD set is in §2 |
| BG palettes | map: 0 (floor), 1 (wall), 5 (body), 6 (spotlight / core); window: 0, 5, 6, 7 | the sanctum reloads 5 and 6, which `hud_init` gave to the Will lane and the MP digits |
| OBJ tiles | 99 distinct | limbs: bank-1 OBJ 88..127 (40 tiles, `gen_limb_tiles`) |
| World | 160x128, one screen | the arena engine (#1301) supports up to 248x248 |

A 248x248 world is 31x31 cells, so it fits the 32x32 hardware BG map whole.
The camera only scrolls; no BG streaming is needed.

## 2. BG tile budget (hard)

Reading every loader for BG ids 0..127 in both VRAM banks (an audit at
328d726c7) gives these per-bank budgets. The full owner tables are on #1300.

**Bank 1 (the main budget): 110 free ids**
- Free: 0-39 and 56-125. Keep 40-55 (today's carapace, reusable) and
  126-127 (the HUD B box).
- Nothing reloads these ids while the sanctum is up. Every later owner
  reloads its own art: Riftwild, Sun Lattice, Leybeam, Cinder, the
  golem/hydra and the death screen.
- Counting today's 16 carapace ids, the body art has **126 bank-1 ids**.

**Bank 0: 74 free ids (84 with the power-up/loot lane cleared)**
- Free: 3, 19-25, 28-39, 49-63, 68-75, 96-123 and 125-127.
- Keep 0-2, 4-18, 26-27, 64-67 and 76-95: the floor and wall, the HUD and
  the in-room text alphabet.
- `room_enter` and the map/font screens overwrite every one of these, so
  sanctum art in bank 0 must be uploaded again after `hud_init` and
  `room_load_dynamic_fx_identity`, on both the entry and the resume path.

**The budget:** 126 (bank 1) + 74 (bank 0) = **200 unique BG tiles at
most**. The art brief targets **180**, which keeps a 20-tile margin for
the step-3 limb poses (§5). A 31x31 world has 961 cells, so the art
must repeat tiles (mirrored halves, a floor pattern); the brief says so.

**Rules the art must keep:**
- **Collision.** A `room_tilemap` id is also a collision id, whichever bank
  it draws from (`room_tile_walkable`, `room_world.c:269`). Walkable body
  art takes ids from the walkable pools: 40-63, 111-122, 9-20 and
  96/105-107. That is 52 bank-1 ids, including today's 40-55, with no collision change. Any other
  id needs a sanctum collision override, added in step 3.
- **Never store an id of 128 or more in `room_tilemap`.** Bit 7 is the
  reachability scratch bit, cleared by `clear_spawn_reachable`. Shared ids
  128..255 (which are also OBJ tiles) must be stamped straight into VRAM
  over a walkable id and stamped again on every redraw. Step 3 uses them
  only if 200 tiles turn out to be too few.
- **Re-stamp on resume.** Closing the Pack, the map or a dialog goes
  through `room_enter`'s resume branch. The sanctum must restore its look
  there, as #1334 now does with `hexa_refresh_attrs`. Every new BG art
  piece joins that refresh.

## 3. Palette budget (hard)

| BG palette | Owner today | In the epic sanctum |
|---|---|---|
| 0 | floor (sanctum `floor_bg`) | floor |
| 1 | wall | body art (walls become art) |
| 2 | crystal | body art (no crystal in the sanctum) |
| 3 | door | body art (no doors) |
| 4 | crack | body art (no cracked walls) |
| 5 | HUD Will lane, reloaded as the carapace body | body |
| 6 | HUD MP digits, reloaded as the spotlight / core | spotlight / heart |
| 7 | HUD | HUD, untouched |

**The art budget is 4 BG palettes (1-4) of 4 colours each, plus 5 for
the body and 6 for the highlight**, both kept from today. The HUD's Will
lane and MP digits already draw in body colours in today's sanctum. Step 3
decides whether they move to palette 7.

OBJ palettes 3-7 are the sanctum's (shots, limbs, spotlight, telegraph);
0-2 stay the hero's.

## 4. Frame and memory budgets

- **Frame time:** `test_arena_frame_time` caps Wolfkin at 1.22 frames a
  pass; it measures 1.217. `test_hexa_dragmar` needs at least 520
  presented frames in its window; main presents 570 (567 with the
  scrolling-arena engine on). Step 3 moves the limbs to the BG with a
  per-frame VBlank budget, and has to buy back what it spends.
- **WRAM:** `limb_tiles[640]` (`enemy_hexa.c`) is a copy buffer. Step 3
  frees it when the limbs leave OBJ. New per-fight state goes in the
  `reach_queue` scratch (`spawn_reach.h` keeps the map).
- **OBJ:** the limbs' 40 bank-1 OBJ tiles (88..127) and their OAM slots
  4..23 are freed when the limbs become BG, for the bullet patterns of
  step 5.

## 5. Art brief for step 2 (for the sprite-eval-pipeline)

- The whole beast, seen from above, coiled around the 248x248 sanctum. The
  hero's area (the "foreground") is the open floor between its coils.
- **At most 180 unique 8x8 tiles** after deduplication with flips. That
  covers the body, the limbs' idle poses and the heart. The limbs'
  wind-up and strike poses, swapped in as tile regions, come out of the
  same 180.
- **6 BG palettes:** 1-4 (4 colours each), 5 for the body and 6 for the
  highlight.
- Walkable floor is at most 2 tile patterns.
- It is generated with gpt-image-2.6-sunburst and quantized to the budget.
  Each candidate is judged after quantization (the tile count is a hard
  reject). Carmelo picks the composition (the 🧑 gate on #1300).

## 6. Difficulty baseline (step 1)

**Harness:** `scripts/balance_arena.py --kinds hexa --stages 9`. Each slice
loads a hero's stage-9 boss checkpoint (`make_stage_states.py`), so it has
that hero's real end-of-run build. The slice takes the hero through the
victory page into the sanctum, as a qualified run does, and plays it with
the maintained PyBoy pilot. The pilot reads RAM: it knows which limb is
spotlit and where every limb is (#839). It runs at four skill tiers:
- **bot:** no filter.
- **skilled, average, nonexpert:** reaction delay, missed dodges, lapses
  and aim error (`HumanFilter`).

Neither bot anticipates a telegraph, because today's patterns are too
short to need it. The pattern-scripted bot that dodges by the limb state
machine is built in step 5, with the patterns it reads.

**"Maxed Normal":** Quintra has no XP, so a build is the items, Will and
HP a run collects. We measure two builds:
- **guaranteed:** the reward curve every run gets. This is the fixture
  build.
- **typical:** the median thorough run, from `balance_stat_curve.py`
  (#1268).

The epic's target is set on **typical**: the build a player who explored
brings.

24 seeds per cell, main 9ec808e68. Each cell is the kill rate and the
median kill time. 24 seeds give about ±10 points of noise.

Normal, guaranteed build:

| Tier | Wolfkin | Sauran | Corvin | Picsean | Vespine |
|---|---|---|---|---|---|
| bot | 62% 49s | 100% 20s | 79% 20s | 100% 23s | 37% 38s |
| skilled | 41% 49s | 100% 22s | 83% 20s | 83% 22s | 33% 32s |
| average | 29% 50s | 100% 22s | 83% 19s | 83% 24s | 8% 45s |
| nonexpert | 25% 50s | 95% 25s | 75% 22s | 91% 27s | 8% 32s |

Normal, typical build:

| Tier | Wolfkin | Sauran | Corvin | Picsean | Vespine |
|---|---|---|---|---|---|
| bot | 37% 53s | 100% 19s | 91% 18s | 100% 21s | 37% 38s |
| skilled | 54% 47s | 100% 21s | 91% 17s | 100% 21s | 25% 35s |
| average | 37% 50s | 100% 20s | 95% 19s | 95% 23s | 16% 41s |
| nonexpert | 8% 57s | 100% 20s | 79% 20s | 79% 23s | 8% 34s |

Easy, guaranteed build: 100% for every hero and tier except Vespine (79%
bot, 91% nonexpert). Kills take 21-50 s.

**What the baseline says:**
1. The fight is short: 20-50 s when the hero wins. Wolfkin and Vespine
   lose by being worn down; their deaths come at a median of 31 s.
2. Skill barely matters. The four tiers are within noise of each other
   for most heroes, so today's Hexa tests a hero's kit, not learning.
3. The heroes are far apart: Sauran is at 95-100% and Vespine at 8-37%.
   The rework must flatten that. The step-4 and step-5 gates are about
   the **spread** between heroes, not only the average.

**Targets for the rework** (gated at steps 4 and 5, for the typical build
on Normal; Carmelo can move them):
- average tier: a 30-60% kill rate on a first attempt, with every hero
  inside a 30-point band;
- bot tier: at least 80% for every hero, so a learned fight can be won;
- a kill takes 4 to 8 minutes. Carmelo's "epic" means minutes, not
  seconds.

## 7. Retry (step 1), already merged

A death in the sanctum used to end the whole run (TRY EASY MODE, the save
wiped, the run recorded). #1332 makes it a checkpoint like #579's
arena-door save: Game Over offers CONTINUE AT GATE, and CONTINUE re-enters
the sanctum against a fresh Hexa with the entry HP.
`test_hexa_checkpoint` pins it. Carmelo's question 2 on #1300 can still
turn this back into a lost run.
