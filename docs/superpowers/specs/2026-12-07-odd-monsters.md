# Odd monsters: average-sized bodies with new movement and stranger attacks

Date: 2026-12-07. Request (Carmelo, Dec 7): more average-sized (16x16, not
tiny, not boss) monsters with more movement patterns and stranger attacks,
including larger projectiles. Lane 13.

## 1. Roster survey and gap list (origin/main `d73f0f33`)

45 enemy ids. Regular (non-boss, non-mini-boss) bodies by size:

- **16x16 (2x2):** Orc (charger), Bomber (walker + death burst), Warlock
  (fan shooter), Cinder Maw (Ember, area caster), Facet Ram (patrol), Stage
  Reaper (one per dungeon), Vault Hand (grabber), Bane Brute (shover). Eight
  bodies, most of them early-game chargers/walkers.
- **8x8:** everything else (27 roster bodies).

Movement already in the engine: walk, chase, charge, drift-and-shoot, orbit
the hero (Spinner), turret, teleport beside the hero (Shade), blink far
(Veil Magus), walk-stop-cast, drop-grab (Vault Hand), zig-zag, reverse-mirror
(Mirror Moth), counter-rush, patrol, split/reform, flutter-rest-dart.

Attacks already in the engine: 8x8 bullets (single, fan, ring, burst, lane
spiral), a BG beam, a lobbed fused bomb, a dormant proximity mine (as its own
body), contact shove/grab, death burst.

**Gaps**

| Missing movement | Missing attack |
|---|---|
| sine drift (travels a lane, bobbing) | any projectile larger than 8x8 |
| figure-8 / lissajous float | boomerang / returning blade |
| wall-hugging along the room rim | splitting shot |
| burrow, hidden travel, surface | slow homing orb you can shoot down |
| leap arc with a landing shadow | ground shockwave on landing |
| true mirror of the hero across the room | delayed mines dropped by a walker |
| | telegraphed lance (aim line, then a fast big bolt) |

Also: only 8 of 35 roster bodies are 16x16, and late stages (Shadow ..
Void) have none except the Brute/Hand specialists.

## 2. Engine: one composable behavior AI

New `AiScriptId::Behavior { movement, attack, period }` (C `AI_BEHAVIOR`,
21). `ai_p0` = movement, `ai_p1` = attack, `ai_p2` = attack period (frames).
Any movement pairs with any attack, so the six new bodies are six combos and
an existing roster body can be switched to a combo by changing one content
line.

Movements (`OddMove`): `SineDrift`, `Figure8`, `WallHug`, `Burrow`, `Leap`,
`MirrorHero`.

Attacks (`OddAttack`): `SplitBoulder` (16x16 rock, bursts into four 8x8
shards at a wall or after ~1 s), `Glaive` (16x16 spinning blade flies out
along the hero's row/column and returns), `HomingOrb` (16x16 orb, slow, steers
toward the hero, 3 HP so it can be shot down, ~3 s life), `Shockwave` (ring
of eight slow 8x8 shots from the body's feet, used on landing/surfacing),
`Lance` (36-frame dotted aim line, then a fast 16x16 bolt down that exact
line), `Mines` (drops a rune mine that arms for 90 frames while blinking,
then bursts into a four-way cross).

Fairness rules for every big attack: a telegraph of at least 24 frames
(Normal; Easy +25%) with a palette flash and `SFX_TICK`; at most two big
16x16 shots live per room; mines are capped at three; nothing fires while
the body is buried, airborne or vanished; nothing fires in the first 45
frames after room entry.

Big shots are ordinary hostile projectile entities (so DEF, i-frames,
shields, Aegis, Will waves and death all behave as for any bullet) tagged
with `ai_data[6] = PROJ_AUX_ODD_SHOT` (0xF8), hitbox 12x12, drawn as 2x2 OBJ
from bank-1 tiles. The Homing Orb also takes player shots.

## 3. The six new bodies (all 16x16, hitbox 13x13)

| id | name | movement | attack | stages (weight %) |
|---|---|---|---|---|
| 45 | Cinder Hopper | Leap | Shockwave | Ember (4) |
| 46 | Rim Glaive | WallHug | Glaive | Frost (4) |
| 47 | Hollow Censer | Figure8 | HomingOrb | Shadow (5) |
| 48 | Grave Mole | Burrow | SplitBoulder | Bloodmoon (4) |
| 49 | Glass Knight | MirrorHero | Lance | Golden Temple (5) |
| 50 | Rune Weaver | SineDrift | Mines | Void (4) |

Batch 1 (45-47) shipped first. Batch 2 (48-50) took over the odd bands
batch 1 opened in Bloodmoon (was Hopper) and Void (was Censer), and the
Golden Temple's last (Mirror Moth) band, so no pool changed its entry
count (see below). One odd body per stage. Batch-1 stats: Hopper HP 18 / speed 48, Glaive HP 16 / speed 56,
Censer HP 20 / speed 40, all damage 2. Periods (`Behavior.period`): Hopper
96 frames between leaps, Glaive 100, Censer 150. Batch 2: Mole HP 22 /
period 60 (surfaced frames before the throw), Knight HP 22 / 110, Weaver
HP 24 / 100, all damage 2. Attacks hit for the body's live damage, so stage
damage bonuses apply to its shots.

### The attack layer

Movements only decide where the body goes and when to attack. Three calls
in `enemy_odd.c` own the rest, keyed on `ai_p1` alone: `atk_begin` locks
the aim (the movement's own axis, or the dominant axis toward the hero),
`atk_tell` runs one telegraph frame (body flash; the Lance also draws its
dotted line), `odd_attack_fire` spawns the shot. `atk_can_fire` holds a
movement out of its tell while the room is at the shot cap. Every movement
pairs with every attack.

### Batch-1 behaviour detail

- **Leap**: stalks slowly, then crouches (flash + `SFX_TICK`) while a
  two-tile shadow marks the landing tile; a 28-frame arc lands on it and
  throws eight embers (four when the screen already holds 12 hostile
  shots). The landing tile is the hero's, shortened until a 16x16 body fits.
- **WallHug**: walks the room rim (turns back at obstacles). When the hero
  is lined up across the room and the period has elapsed, it rears up
  (24-frame flash) and throws a glaive along that lane. The glaive flies up
  to 40 frames or to a wall, hovers, then homes back to its thrower and is
  caught; it dies with its thrower.
- **Figure8**: a lissajous drift (28 x 14 px) around an anchor tile that
  creeps toward a distant hero and away from a close one. Every period it
  holds still and rings (30-frame flash) and releases a slow homing orb
  (max 0.75 px/frame, steers 1/32 px per frame). Three player shots pop it.
  Lifetime 180 frames; it outlives its censer. Melee blades cut it in one
  stroke (a deliberate reward for closing in).
- **Burrow**: surfaced, it waits the period, flashes 24 frames and lobs a
  boulder; recovers 30 frames, flashes 16 frames and digs in. Buried, its
  `EF_ON_SCREEN` stays clear, so no collision, targeting or draw pass sees
  it, and a two-piece dirt mound (the landing-shadow tiles) tracks it as it
  creeps toward the hero (0.5 px/frame), backing off inside 24 px. After
  30 frames it surfaces 24..40 px from the hero (after 120 frames anywhere
  at least 24 px off, after 180 wherever it is), after a 20-frame rumble,
  so it breaks out beside the hero, not under them.
  Burying needs a one-screen room: the entity pass ticks every enemy there
  regardless of `EF_ON_SCREEN`, and the camera-sector visibility refresh
  never runs. In a wide scrolling room the entity pass would freeze a body
  without the flag (and the home bank has no room for an exception), so
  there the mole plows the same route above ground, still hittable.
- **SplitBoulder**: a 16x16 rock at 1.5 px/frame toward where the hero
  stood; a wall or 54 frames bursts it into four diagonal 8x8 shards.
- **MirrorHero**: walks to the hero's reflection across the room's
  vertical centre line, on the hero's row (half speed in the last 16 px).
  A reflection within 24 px of the hero is pushed 32 px off, so it never
  just chases. Pinned against an obstacle for 12 frames, it sidesteps 24
  frames along the other axis. When the hero shares its row or column and
  the period has passed, it holds still for 36 frames while up to six dots
  mark the lane every 20 px, then fires.
- **Lance**: a 16x16 bolt at 4 px/frame straight down the locked lane;
  dies at a wall.
- **SineDrift**: crosses the room on its lane at 0.5 px/frame, bobbing
  +-12 px on a sine, turning at walls and room edges. The lane row creeps
  one tile toward the hero's row every 128 frames. Every period it hovers
  for a 24-frame tell and drops a mine.
- **Mines**: laid at the body's feet, a stationary 16x16 rune that hurts on
  contact, blinks from frame 50, and at frame 90 bursts into a four-way
  cross of 8x8 shots. Three per room; they do not count toward the
  two-big-shot cap.
- Odd shots have no player-owned mover, so nothing converts them: the
  Mirror tool's reflection shatters them (`projectile.c` kills a
  player-owned odd shot; the check moved there from `dungeon_tools.c`
  because bank 8 hit its floor) and the Mirror magic breaks them like a
  boss shot. Erasers (vortex, Will waves) delete them as
  usual.

Stats follow the stage curve of their neighbours (HP 14-26, damage 2, score
48-80). Weights are carved from the *last* entries of each pool so earlier
CDF bands (and every seed-pinned test) keep their rolls; `MAX_POOL` /
`STAGE_POOL_MAX` rise from 10 to 11 (the pool tables live in the home
bank, which had 40 bytes free; 12 overflowed it). Batch 2 must either swap
weights inside an 11-entry pool or flatten the tables to a jagged array;
it swapped ids inside existing entries.
Crystal Caverns and Verdant Hollow are untouched (attract demos,
fixed-roster performance fixture).

A pool's entry count still moves the room roster picks (`stage_pool_n`
indexes the Command/Pair species walk), so a new entry reshuffles which
species lead a seed's rooms. Golden Temple was meant to host the Glaive too,
but its 11th entry moved the pinned full-campaign Waystone (seed 2064128163)
onto a Hex Walker + Sun Basilisk Command roster. The lattice drops the
basilisk and the Hex Walker cap of 3 thins the guard pack below 5 (#542).
Golden keeps main's ten entries: the Glass Knight replaces the Mirror Moth
(37) in the last band, which Shadow and Bloodmoon still roll.

Caps: two of each per room at room population (reinforcement waves and
mini-boss escorts arrive later and can add more; the two-big-shot cap still
bounds the screen) (over-cap bodies become the room's themed
species, keeping their slot and stage bonuses); they are excluded from
"fill the room" picks (same rule as the other specialists), never in
towns, boss rooms or the Hexa sanctum, which do not roll stage pools.

## 4. Art and VRAM

GPT Image 2.6 Sunburst renders, quantized to 3-colour OBJ palettes by
`scripts/gen_odd_art.py` (grids committed as JSON, raw renders not
committed). Two frames per body, both resident:

- Bank-1 OBJ 112..119 (slot A) and 120..127 (slot B, still unused): free
  in every dungeon stage (only Hexa's sanctum and the disabled Gloam Reaver
  touch 112..127; the new bodies never appear there).
- Each stage loads one body into slot A: `odd_art_load(stage)` runs from
  `room_load_dynamic_fx_identity` on every room entry and Pack resume.
- Projectile tiles: bank-1 217..220 orb, 221/222 glaive spin frames (one
  quadrant drawn four times with flips), 223 landing shadow / dirt mound
  (half, flipped), 245 boulder quadrant, 246 mine quadrant, 247/248 lance
  pointing right (top half; the bottom is the same tiles flipped), 249/250
  lance pointing down (left half; the right is flipped), 251 aim-line dot.
  The lance is drawn in four orientations from those four tiles. 252..255
  are free.
- Shots take their owner's palette. The Glass Knight is blue glass
  (palette 3): gold vanished on the Golden Temple floor.

Drawing reuses the shared 16x16 path (`enemy_is_big16`) with the bank bit
OR-ed in for ids 45+ at draw time (alpha, elite and status tints write
bare palettes); the asm fast scan in `entity_draw_run.c` sends them
to the general path. Every drawn piece uses the existing OAM allocator or
the specialist extras pass; a 16x16 body or shot is 2 sprites per scanline.

## 5. Tests (headless PyBoy)

Per body: spawns only in its intended stages (pool scan via the generated
tables + a seeded room roll), movement signature, attack fires after its
telegraph, the attack damages the hero, the body is killable and drops loot.
Plus: big-shot cap, homing orb shot down, no fire in the first 45 frames.

An odd body never serves as the return-echo champion (the 24x24 cloak is
bank-0 art and the champion's HP gate lives in `ai_data[6]`): it becomes the
room's themed species at population time and keeps the champion HP. Enemy
scratch keeps `ai_data[3]` bit 0 clear, because `status.c` reads it as the
Colossus flag on any enemy.
