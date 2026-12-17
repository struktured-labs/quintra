# Spike wheels (#1376)

Part of the hazard pass in #1371. A spike wheel is a solid 2x2 hub with an
arm of spiked balls that snaps round it on a steady beat. From Shadow Keep
on, a wheel can have two opposite arms. It stacks on the magma swells
(#1374, #1394) and the #1152 room-trap framework, and it reuses their room
rules, seed, scratch bytes and tile tricks.

## Shape

```
. . . . . . . .      angle 0 (north): the arm runs up from the hub's right
. . . . o . . .      column. Each quarter turn maps it onto the next side:
. . . . o . . .      east from the lower row, south from the left column,
. . . . o . . .      west from the upper row. So the eight positions form
. . . H H . . .      one pinwheel.
. . . H H . . .
. . . . . . . .      Straight arms are 3 balls, diagonal arms 2, which gives
. . . . . . . .      the same reach. The sweep is the 8x8 round the hub.
```

- The hub is four `BGT_PILLAR` tiles. It is solid and stops shots.
- The arm is `BGT_WHEEL_BALL`. It costs half a heart, like the floor
  spikes, then gives 40 i-frames and a stumble.
- `BGT_WHEEL_SHADOW` marks where the arm lands next. It shows for the last
  24 of each step's 48 passes and is harmless.
- A turn takes about 6.4 s. The first step comes a beat and a half after
  room entry.
- The direction (clockwise or counter-clockwise) and the start angle come
  from the seed.
- Balls and shadows are floor to everyone (`room_tile_walkable`).
  - Enemies walk over the arm unharmed, so a turning arm never walls a
    monster in. That is also why the arm doesn't stop or hurt them.
  - Shots fly over the arm.
- A stumble may land on an arm cell. Bank 35 has no room to skip those
  cells. The hero has i-frames when it happens, and the arm moves on.

## Where

- Dungeon rooms that `traps_allowed()` accepts (the hazard family's rules),
  except the stage pocket and the Kite Kennel.
- From the Frost Vault (stage index 3) on, and only in a room with no magma
  swells. The swells roll first, and the two share the scratch bytes.
- 4 rooms in 7 roll for a wheel (`trap_seed(TRAP_SALT_WHEEL_ROLL)`, salt
  18). The site search (`TRAP_SALT_WHEEL_PLACE`, 19) walks an even grid with
  a prime stride. The salt list in `trap_hazards.h` keeps every hazard's
  rolls apart.
- The site needs the whole 8x8 sweep on plain floor, off the Law altar
  cells, sharing no tile with another hazard's footprint (#1439,
  `trap_box_clear`: every wall slot's `trap_slot_box` and every Glare
  Sentry dome; a press plate or a pendulum's swing reads as plain floor).
- Every door, or sealed door, must be at least 4 tiles from the sweep, and
  the hero at least 3.
- No enemy may start on the hub or the cells around it. The arm's start
  angle turns until no enemy starts on or beside it. Enemies may start
  elsewhere in the sweep, since the arm passes over them harmlessly.
- On placement the sweep is repainted as plain `BGT_FLOOR`, so it reads as
  one clean disc.
- Big open squares are scarce. With the trap rules, a wheel turns up in a
  few percent of the rooms from stage 3 on.
- The arm never seals a route: it covers a few tiles of an open 8x8 square,
  and those tiles hurt rather than block. The hub is only 2x2.
- `trap_hash`'s low bits ignore the stage, so every wheel roll takes a
  modulo, which mixes all of them.

## Tiles and art

- Ball and shadow are logical tiles 26 and 27. In VRAM bank 0 they are the
  Will bar's tiles, which only the window draws.
- Their art lives at bank-1 tiles 26 and 27, which belong to the Riftwild
  atlas alone. It is drawn in the amber crack palette, the floor spikes'
  palette.
- The art is uploaded on entry and at every step, which also heals any
  overwrite.
- No OBJs are used, so the OAM cap and the 10-per-line limit never see a
  wheel.

The art came from the sprite-eval pipeline (gpt-image-2.6-sunburst, Claude
judging). It is 8x8 in the crack palette, with no outline ring and nothing
hand-drawn.

- Ball: B, the r1 tournament winner (3.78).
- Shadow: E from r5 (3.78), the ball's flat burnt-orange ghost.
  - The early shadow rounds came back empty, for two reasons. The generator
    crowded the frames into one third of the image. The quantiser's halo
    rule also strips outline-index cells that touch no fill, and the
    shadow is drawn entirely in the outline colour.
  - r5 moved the outline index to yellow.
- `scripts/gen_wheel_art.py` turns `assets/spike_wheel/*.png` into
  `src/game/trap_wheel_art.h`. `--check` runs in CI.

## State and code

- When `reach_queue` byte 667 (the swell count) is `WHEEL_MARK` (0x80),
  bytes 608..613 hold `wheel_state_t`: hub x/y, angle, timer, direction and
  arm count.
- The room frame's one-byte gate already covers it. `trap_magma_tick`
  hands a wheel room to `trap_wheel_tick`.
- `trap_wheel.c` sits in bank 44, beside `trap_magma.c`, and shares its
  helpers through `trap_floor.h`. Each step repaints at most 12 cells in
  one VBlank.

## Test

`scripts/test_trap_spike_wheel.py` (in CI) uses three real generated
fixtures:

- Frost Vault: one arm, counter-clockwise.
- Golden Temple: clockwise, two arms. (Toxic Mire rolls thorn blooms first
  since #1383, which took the old stage-4 room.)
- Bloodmoon: two opposite arms, clockwise. (Shadow Keep's room now holds a
  pivot floor, #1378.)

It checks:

- The hub's pillars, the arm, plain floor in the sweep, no door within 4
  tiles and the hero clear.
- Steps through the angles in the seeded direction: each lands where the
  table says and clears the old cells.
- The shadow shows at least 20 frames before each step, and steps are at
  least 40 frames apart.
- A ball costs half a heart. The shadow is harmless. The hub stops the
  hero. A ball at one half-heart is death.
- No wheel in Ember Depths.

`--gif PATH` writes the capture GIF.
