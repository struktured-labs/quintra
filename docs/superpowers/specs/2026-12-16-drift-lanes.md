# Drift lanes (#1381)

A drift lane is a band of chevron floor that carries the hero and walking
enemies one way, then flips on a telegraphed beat. It's one of the dynamic
room hazards (#1371), built on the room-trap framework (#1152) and stacked on
the magma swells (#1374). Code: `src/game/trap_drift.c` (bank 46), with
`trap_drift.h`.

![A drift lane carries the hero, flashes, flips and carries the hero back](../../previews/drift/drift-lanes.gif)

## Where

- **Stages:** Golden Temple (stage index 6) is the drift dungeon. Three
  rooms in five roll for lanes there. Bloodmoon and the Void Sanctum (7, 8)
  roll two in seven, as does the post-win descent. Earlier dungeons have
  none, Frost Vault (3) included.
- **Rooms:** only rooms the trap rules allow (`trap_room_allowed`), so never
  a boss room, Boss Rush, a mini-boss or Warden court, a shop, town,
  sanctuary, relic cache, puzzle room, stage-event room, hunt encounter or
  the Riftwild. The stage pocket (the Tone Path in Golden Temple) and the
  Kite Kennel are also excluded.
- **Count:** 1-2 lanes a room. Each lane is **2 tiles wide and 6-10 long**,
  horizontal or vertical.
- **Seeding:** lanes come from `trap_seed` with their own salts,
  `TRAP_SALT_DRIFT_ROLL` 10 and `TRAP_SALT_DRIFT_PLACE` 11. A revisit or a
  Continue rebuilds the same lanes, and procgen's RNG stream is untouched
  (C/Rust parity holds).
- **Order:** lanes are laid at the end of `procgen_repair_enemy_spawns`,
  after the traps and swells (`stage_event_prepare_room`) and once every
  spawn is settled. A lane is walkable, so the repair pass could otherwise
  move a body onto one.

### Placement rules (fair first)

- The lane itself lies on plain floor (`BGT_FLOOR`, `FLOOR2`, `FLOOR3`).
- Its one-tile ring is floor or solid scenery (wall, pillar, crystal,
  rubble). Scenery just stops the carry, like a wall does.
- It never comes within 4 tiles of a door, and doors are found on the
  room's edge.
- It is never within 4 tiles of where the hero arrives.
- No enemy may stand on the lane or its ring when it is laid.
- It never lies *along* a door-to-door cross lane (columns 9-10, rows 8-9).
  It may cross one, which only speeds up or slows down the walk.
- Two lanes keep 2 tiles of floor between them.
- Hazards stay 3 tiles from the lane's sides and 4 from either end (both
  ends lead downstream on some beat). These are pits, magma glow and lava,
  floor spikes, wall launchers, Rift Sink seals (#1380) and magma swells,
  the swells tested by their rectangles because a crust is ordinary cracked
  floor. So the carry always ends on safe ground, or against scenery that
  stops it, with room to react.
- Never on Law cells.

### Search cost

- Candidates are top-left tiles from (3,3), visited by a prime stride from a
  seeded start, with no division per spot.
- At each spot: first the tests that read no tiles, then one run-length pass
  (`lane_run`) gives the longest legal lane. Then `site_ok` checks the end
  caps, doors, hazards and enemies, for the longest lane and then for 6.
- At most 48 spots.
- Coverage: replayed on three cluttered Golden Temple courts over all 256
  seeds, 48 spots lay a lane every time and both lanes for 96% (40 spots
  missed 1.3%).
- Measured build cost of `trap_drift_prepare` (inclusive, PyBoy cycles):
  - 3-8 frames in a room that places lanes.
  - About 9 in the worst case, a room that searches all 48 spots and finds
    nothing.
  - 0 in a room that doesn't roll.
  - For comparison, the traps and magma in the same rooms cost 5-23.
- The test caps the build at 12 frames.

## Carry

- Anything whose feet centre is on a lane tile is nudged 1 px along it
  every other room pass, about half walking pace. That covers the hero
  (`room_step_ok`, the step's own collision) and enemies (`enemy_try_step`).
- Walls, pillars and scenery stop the carry.
- The hero can walk against the drift (still making way), cross it, ride it
  or dodge-dash out.
- The carry ends where the lane does: the hero comes to rest with the feet
  one tile past the end.
- The carry and the art upload run on alternate passes, so no pass pays for
  both.

## The beat (room passes; #1361: timers count passes, not frames)

- All lanes in a room share one beat of 40 units of 8 passes: 320 passes,
  about 5.3 s, in one direction, then they flip.
- The last 8 units (64 passes, about 1 s) are the **warning**:
  - A tick sounds (`SFX_TICK`) as it starts.
  - The chevrons flash, alternating every 8 passes between the live arrow
    and a bright arrow pointing the **coming** way.
- The chevrons scroll the way they point at the carry speed, 1 px per 2
  passes, by rewriting the tile art (no map writes).

## Tiles and art

- **Tile ids:** `BGT_DRIFT_H` 105 and `BGT_DRIFT_V` 106. These reuse the
  Riftwild's mud and sand ids, which `room_tile_walkable` already passes for
  the hero and for enemies.
  - The pilot's `WALKABLE` set already includes them.
  - Shots fly over them.
  - They are not in the spawn flood's table, so a reward never snaps onto a
    lane.
- **Drawing:** they draw from VRAM **bank 1** in the stage's crystal palette
  (`BGA_DRIFT` = `BGPAL_CRYSTAL | 0x08`, `tiles_area.c`).
  - No room uploads bank-1 99..111, and the Riftwild draws its mud and sand
    from bank 0.
  - #1401's pivot rails take 109/110 the same way.
- **Upload:** `trap_drift.c` rewrites both tiles every other pass, so a
  resume, vignette or Compass that overwrote them heals at once.
- **Source:** the art came from the sprite-eval pipeline
  (`tools/sprite_eval/quintra-drift-chevron.yaml`, gpt-image-2.6-sunburst,
  Claude judging, cute appeal weighted 2x). One 8x8 tile points down, and
  `scripts/gen_drift_art.py` makes the other three directions (mirror and
  transpose) and the bright warning copies.
  - Round 1: all 8 candidates failed only the palette gate. Their mean
    residual was 64-69 against 45, because the model renders a warmer gold
    than the Golden Temple ramp. Quantizing maps them cleanly, so the gate
    went to 80.
  - Round 2: 11 of 12 passed. The duel winner J fills the whole tile, and
    the judge's own note calls it "blocky and wide". Tiled into a lane, J
    (and B) fuse into a zigzag.
  - **Pick: G** (panel 3.71, tied best, top three), a chunky V with dark
    ground around it. In a 2x8 lane mock-up in all three late-stage
    palettes, it reads as separate arrows
    (`docs/previews/drift/chevron-picks.png`: J, B, G, A, I).
- **Generator:** `gen_drift_art.py --import <run>/candidates/G.json` writes
  `assets/drift/chevron.png`. Plain `gen_drift_art.py` writes
  `src/game/trap_drift_art.h`, and `--check` fails on drift. The test runs
  that check, because `ci.yml` is not this lane's to edit.

## State

- Byte **641** of `reach_queue` is the whole state, and the lanes live in
  the tilemap:
  - bit 7: live
  - bit 6: the drift runs toward -x / -y
  - bits 0..5: the beat
- Byte 641 is also the Tone Path pocket's last field (`inside`, only ever
  0/1), and the Tone Path is a Golden Temple room. So:
  - drift's live mark is bit 7;
  - the room frame tests that bit;
  - `trap_drift_prepare` leaves the byte alone while the pocket is live
    (`rime_live == 7`), because the pocket has already prepared it.
- The Riftwild fit maps write the byte only inside procgen, and the tick
  drops it in the Riftwild.
- `spawn_reach.h` lists every borrower.

## Test

`scripts/test_trap_drift.py` (in `pyboy_suite.txt`), on real generated rooms
from seed 0xCAFE1234:

- **placement** (Golden Temple cells 11 and 13, Void Sanctum cell 8):
  - rectangles 2 wide and 6-10 long;
  - the ring, door, hazard, cross-lane, hero and enemy rules above, with the
    enemies read when placement runs;
  - the bank-1 crystal attribute;
  - a second boot lays the same lanes;
  - the build stays under 12 frames.
- **carry:**
  - 14-21 px in 40 passes, monotone and on the axis;
  - the ride ends one tile past the lane;
  - a wall dropped into the lane holds the hero still;
  - walking against the drift still makes 8+ px in 30 frames.
- **enemy:** A/B from one save state, lanes live against lanes switched off.
  The enemy is carried 6+ px more.
- **beat:**
  - flips 320 passes apart;
  - warnings of 60+ frames;
  - VRAM tile 105 is the live arrow (scrolled) outside the warning;
  - in the warning it alternates with the bright arrow of the coming way.
- **never:** the Tone Path, five Frost Vault cells and two Shadow Keep cells
  have no lanes.
- `--gif PATH` records the ride, flash and flip
  (`docs/previews/drift/drift-lanes.gif`).
