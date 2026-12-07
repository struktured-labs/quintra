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
| 45 | Cinder Hopper | Leap | Shockwave | Ember (4), Bloodmoon (4) |
| 46 | Rim Glaive | WallHug | Glaive | Frost (4) |
| 47 | Hollow Censer | Figure8 | HomingOrb | Shadow (5), Void (4) |
| 48 | Grave Mole | Burrow | SplitBoulder | batch 2 |
| 49 | Glass Knight | MirrorHero | Lance | batch 2 |
| 50 | Rune Weaver | SineDrift | Mines | batch 2 |

Batch 1 (45-47) shipped first; stage lists for 48-50 are set when batch 2
lands. Batch-1 stats: Hopper HP 18 / speed 48, Glaive HP 16 / speed 56,
Censer HP 20 / speed 40, all damage 2. Periods (`Behavior.period`): Hopper
96 frames between leaps, Glaive 100, Censer 150.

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
weights inside an 11-entry pool or flatten the tables to a jagged array.
Crystal Caverns and Verdant Hollow are untouched (attract demos,
fixed-roster performance fixture).

A pool's entry count still moves the room roster picks (`stage_pool_n`
indexes the Command/Pair species walk), so a new entry reshuffles which
species lead a seed's rooms. Golden Temple was meant to host the Glaive too,
but its 11th entry moved the pinned full-campaign Waystone (seed 2064128163)
onto a Hex Walker + Sun Basilisk Command roster. The lattice drops the
basilisk and the Hex Walker cap of 3 thins the guard pack below 5. Golden
keeps main's pool until that thin-room case is fixed.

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

- Bank-1 OBJ 112..119 (slot A), 120..127 (slot B), 245..252 (slot C): free
  in every dungeon stage (only Hexa's sanctum and the disabled Gloam Reaver
  touch 112..127; the new bodies never appear there).
- Each stage loads at most three of the six bodies, so slots are
  stage-multiplexed: `odd_art_load(stage)` runs from
  `room_load_dynamic_fx_identity` on every room entry and Pack resume.
- Projectile tiles: bank-1 217..220 orb, 221/222 glaive spin frames (one
  quadrant drawn four times with flips), 223 landing shadow (half, flipped);
  253..255 reserved for batch 2.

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
