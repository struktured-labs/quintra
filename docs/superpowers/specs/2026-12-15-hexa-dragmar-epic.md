# Hexa Dragmar, the epic rework (#1300): step 0, budgets and baseline

> **Changed Dec 25 (#1818):** the heads can be shot down once their own hatchlings are
> cleared: `2026-12-25-hexa-heads.md`. Where this file calls them armour for the whole
> fight, that one holds.

Status: step 0 of the plan on #1300 (lane 5). This file fixes the hard
budgets every later step is built to, and records the difficulty baseline
that every later step is measured against. All numbers were measured on the
cart or read from the code at main 9ec808e68 (after #1311). §8 folds in the
Gemini Carbon design review posted on #1300.

**In short:**
- Today's Hexa is a one-screen fight that a stage-9 hero kills in 20 to
  50 seconds. The target is a long, learned fight over a 248x248 sanctum.
- The art budget is about 180 BG tiles and 4 BG palettes, plus whatever
  the limbs free when they move from sprites to the BG.
- Already done: the sanctum checkpoint no longer depends on `room_counter`
  (#1332; real runs already kept it, see §7), and two bugs that wiped the
  carapace are fixed (#1334).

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
| 4 | crack | area-attack floor marks (§8, P1 #5) |
| 5 | HUD Will lane, reloaded as the carapace body | body |
| 6 | HUD MP digits, reloaded as the spotlight / core | spotlight / heart |
| 7 | HUD | HUD, untouched |

**The art budget is 3 BG palettes (1-3) of 4 colours each, plus 5 for
the body and 6 for the highlight**, both kept from today. Palette 4 is
kept for the area-attack floor marks: a telegraph retints floor cells to
palette 4 instead of copying new tiles. The HUD's Will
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
- **Speed today:** Hexa's fight runs 10011 emulated frames for 6000 game
  frames (the #1328 trace, phases 1-2 to the kill): 1.67 frames a game
  frame, about 60% speed. §8 sets the gate.

## 5. Art brief for step 2 (for the sprite-eval-pipeline)

- The whole beast, seen from above, coiled around the 248x248 sanctum. The
  hero's area (the "foreground") is the open floor between its coils.
- **At most 180 unique 8x8 tiles** after deduplication with flips. That
  covers the body, the limbs' idle poses and the heart. The limbs'
  wind-up and strike poses, swapped in as tile regions, come out of the
  same 180.
- **5 BG palettes:** 1-3 (4 colours each), 5 for the body and 6 for the
  highlight. Palette 4 is the floor-mark palette, not art.
- **Every pose is resident.** The idle, wind-up and strike poses of each
  limb, and the tail's sweep frames, all count inside the 180. A pose
  change rewrites map and attribute cells, never tile data (§8, P1 #4).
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

## 7. Retry (step 1)

A real run reaches the sanctum from the Void Lord arena, and `room_counter`
stays 220 (`run_state_boss_room(9)` clamps to it). So a death there already
kept the arena-door checkpoint on main: CONTINUE AT GATE, a fresh Hexa, the
run not recorded. This was re-measured from a stage-9 checkpoint on the
pre-#1332 ROM. My first claim that it ended the run came from the test
fixture, which enters from a stage-1 room; the Gemini review's coordinator
caught it.

#1332 keys the checkpoint to the sanctum itself (`RUN_HEXA_SANCTUM_BIT`
with 9 bosses beaten). That keeps it working when step 3 rebuilds the
sanctum's world, and on any path that doesn't come through room 220.
`test_hexa_checkpoint` pins it. Carmelo's question 2 on #1300 can still
make a death here cost the run.

## 8. Gemini Carbon review, folded in

The review is the comment "Gemini Carbon design review of the #1300 rework
plan" on #1300 (gemini-4-carbon). For each finding, what changes:

| # | Finding | Decision |
|---|---|---|
| P0 1 | A sanctum death ends the run | Not a bug on the real path (§7). #1332 hardens it. |
| P0 2 | Frame time and sprites before broods and bullet hell | **Adopted, with a different floor.** Today's fight is at about 60% speed (§4), so Carbon's 80% floor would mean making today's fight 25% faster first. The gate is instead: **the epic fight is never slower than today's 1.67 frames a game frame** in any phase, measured by a sanctum version of `test_arena_frame_time` from step 3, with ≤1.5 as the step-7 target. At most **3 live broods** at once; brood AI is anchored or pattern-driven, with no pathfinding. Sprites are 8x8 (LCDC 0xE3), so a 16x16 brood is 2 OBJ on each of its lines, as is the hero. The hero and 3 broods on one line take 8 of the 10 per-line sprites and leave 2 for shots, so broods keep apart vertically and step 5's patterns are checked against the line cap with `test_oam_line_cap_all`. |
| P0 3 | Keep the rare-item skip off the save layout | **Adopted.** Step 8 keeps per-run progress in run state, and anything that lasts across runs in a free `meta_flags` bit. Bits 0-3 are taken (`sram.h`: Void Lord cleared, Hexa beaten, cutscenes off, Farfold crown), so bits 4-7 are free, not 2-7 as the review says. No layout change, no `META_VERSION` bump. |
| P1 4 | Animate limbs by tilemap swaps | **Adopted.** Every pose is resident (§5). A pose change writes at most one 4x4 map rectangle plus its attributes in a frame, split over 2 frames if needed. Tile data is never copied mid-fight. Carbon's point that bank 1 has more room is right; §2 counts 126 bank-1 ids. |
| P1 5 | The BG tail sweep and floor marks | **Adopted.** The tail sweeps along tile-aligned lanes. Telegraphs retint floor cells to palette 4 (§3). A few OBJ mark the shockwave edges. |
| P1 6 | Readability while scrolling | **Adopted.** The camera biases toward the attacking limb during a dense pattern; it uses the camera tables from #1317. Shots from a limb out of view are capped in speed. Every attack that starts out of view keeps the engine's minimum 30-tick warning (`ARENA_CUE_MIN_WARN`, #1324). The cue arrows' 2 sprites count in the sprite budget. |
| P2 7 | A third, reactive tuning bot | **Already covered.** The baseline's skilled tier reacts after 15 frames with no phase knowledge, average after 21 and nonexpert after 27 (`balance_arena.py` `PROFILES`). Step 7 gates on these tiers, not only on the scripted bot. |
| P2 8 | Tie the farewell lore to the sixth spark and Solmar | **Adopted** for step 6; it coordinates with #1302. |
| Other | Scratch WRAM above 0..607 | **Adopted:** new fight state sits above byte 607 of `reach_queue`, with a `_Static_assert` at its definition. |
| Other | Boss Rush fight 10 | **Adopted:** fight 10's scaling uses brood HP and wave timing, never more than 3 live broods, so the sprite and CPU caps hold. |
| Other | The 12-shot cap counts shots, not sprites | Noted: step 5's sprite budget counts OBJ (a shot is 1 OBJ today), and the line cap is checked by test. |
| Coordinator | The ending after a Hexa kill | Plan unchanged: `victory.c` plays `ENDING_HEXA_CODA` (8 s) on a Hexa clear. |
| Coordinator | The heart finale | Kept as the lane's implementation choice for the final beat after phase 3, and as the rare-item skip's target. |
