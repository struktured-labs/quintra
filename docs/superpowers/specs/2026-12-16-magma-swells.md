# Magma swells (#1374)

Part of the hazard pass in #1371: levels should feel more alive. A magma
swell is a patch of floor that wakes on a beat. It glows, surfaces into
lava, cools and crusts over again. It is built on the #1152 room-trap
framework (`trap_hazards.c`) and uses that framework's room rules and seed.

## Where

- Swells only go in rooms that `traps_allowed()` accepts: large 31x31 dungeon
  fields that are not a town, shop, sanctuary, hunt, stage event, puzzle,
  hidden secret, entry cell or Warden cell. They are also kept out of the
  stage pocket (`rime_cell`: the Rime chamber, Ember Crucible, Tone Path and
  so on) and the Kite Kennel, which own the same scratch bytes.
- No swells in a boss room, the Riftwild, stages 0-1 or the Frost Vault.
- Ember Depths, the magma dungeon, rolls for swells in 3 rooms in 5 (one or
  two swells). From Toxic Mire on, 2 rooms in 7 roll (one to three swells). The rolls take a modulo: `trap_hash`'s low bits ignore the stage.
  About half of the rolled rooms then fail the trap rules. The rolls are
  `trap_seed(TRAP_SALT_MAGMA_ROLL)` and `trap_seed(TRAP_SALT_MAGMA_PLACE)` (salts 16/17; the salt list in `trap_hazards.h` keeps the hazard family collision-free): seeded from the run, the stage and the
  cell, so a resume rebuilds the same room.
- Shapes are 4x2 and 2x4 bands, plus 4x4 pools from Shadow Keep on. Every
  swell is at least 2x2.
- A swell sits on an even grid walked with a prime stride (the pit's
  placement grid). It needs plain floor under it and a 1-tile ring around
  it. It keeps 4 tiles from any door, 5 tiles from the hero's entry tile and
  2 tiles from another swell. It stays off the door-to-door lanes (columns
  9-10, rows 8-9) and off the Law altar cells, and it never covers an enemy
  spawn or that spawn's ring.
- A swell shares no tile with another hazard's footprint (#1439,
  `trap_box_clear`): a wall slot's `trap_slot_box` (spike apron, press
  plate, shear run, pendulum swing, pivot ring) or a Glare Sentry dome. A
  press plate and a pendulum's swing read as plain floor, so the tile test
  alone let a swell cover them. Only the swell's own tiles are tested, not
  its ring, so a swell beside a plate stays where it was.
- A swell may close a lane, but only while it is molten, which is under a
  third of the beat. The hero waits for the crust, so it never seals a
  route. A pit, which is open for good, needs the 2-tile ring instead.

## The beat (passes of the room frame)

| phase   | tile                        | passes | what it does                  |
|---------|-----------------------------|--------|-------------------------------|
| crust   | `BGT_FLOOR2` (stage floor)  | 150    | safe floor                    |
| glow    | `BGT_MAGMA_GLOW` (4)        | 54     | the warning (SFX_TICK); safe  |
| molten  | `BGT_MAGMA_MOLTEN` (6)      | 96     | burns; the tile boils (2 frames) |
| cooling | `BGT_MAGMA_GLOW` (4)        | 30     | safe again                    |

- The first swell glows two seconds after room entry, and each later swell
  a second after the one before, so a room is never all lava at once.
- A crust holds while an enemy stands on it, re-checking every 30 passes.
  At most one swell is repainted per pass. Each repaint uses the same
  one-VBlank patch as the wall spikes.

## Burn

Feet on molten lava with no i-frames:

- Lose 2 hp (one heart), get 50 i-frames, take the hitstop and shake, then
  stumble to the nearest safe tile.
- If 2 hp or less remain, the hero dies, unless a Phoenix Thread revives
  them (they stumble off).
- A knockback can push the hero onto a swell, because bank 35 has no room
  for a second probe. The hit's i-frames cover it, and the hero walks off.

## Tiles and art

- The crust is the stage's own cracked floor (`BGT_FLOOR2`, per stage since
  #1110), so a swell at rest is part of the room.
- Glow and molten borrow logical tiles 4 and 6 from VRAM bank 1, the same
  way the pit uses 5. In bank 0 those ids are the HUD hearts. In bank 1 they
  are the Riftwild atlas, which only the Riftwild loads.
- `trap_magma.c` uploads the art when a room with swells is entered, and
  again every 12 passes as the boil flips frames. That also repairs anything
  that overwrote the tiles.
- Tiles 4..6 form one range: walkable for the hero only (`room_step.c`,
  `room_collision.c`), skipped as stumble targets, and solid for enemies.
  Ids below `BGT_FLOOR3` let shots fly over.
- Palette: `BGPAL_CRACK` (4), the amber of the cracked secret walls. It is
  the same in every stage, so there is no per-stage palette work.

The art came from the sprite-eval pipeline (gpt-image-2.6-sunburst, Claude
judging). Each tile is 8x8 in the crack palette's three colours over its
near-black, with no outline ring. Nothing is hand-drawn.

- Round 1: molten winners only. Every glow candidate failed the mass gate,
  because the reference was too bright.
- Round 2: the glow reference was redrawn as a crack on dark rock, and its
  gates were loosened.
- Picks, each from the judged top three, chosen by how a 4x4 pool reads:
  - glow E (3.22): a clean crack web on dark rock, which reads differently
    from the lava.
  - molten_a H (3.33) and molten_b F (3.11): one look between them, so the
    two-frame boil reads as a boil rather than a flicker.
- `scripts/gen_magma_art.py` turns `assets/magma/*.png` into
  `src/game/trap_magma_art.h`. `--import DIR` takes sprite-eval winners, and
  `--check` (in CI) fails on drift.

## State

`reach_queue` scratch (see `spawn_reach.h`):

- Bytes 608..626 hold `magma_state_t`: x, y, w, h, phase and timer for up to
  3 swells, plus the anim counter.
- Byte 667 is the count. It is zeroed on every dungeon room build. Only the
  Riftwild fit maps also write it, and the tick drops it there.

The room frame calls `trap_magma_tick()` only when
`!procgen_current_room_is_boss && magma_count`. That is the same one-byte
gate as the trap tick, so rooms without swells pay nothing.

## Test

`scripts/test_trap_magma.py` (in CI) runs on real generated cells, seed
0xCAFE1234. It checks:

- Placement in Ember Depths: two swells, each at least 2x2, on cracked
  floor, no door within 4 tiles, and not on the hero's entry.
- The beat: crust → glow → molten → cooling → crust → glow, with the right
  tile in each phase.
- The bank-1 art bytes match the header.
- The glow lasts at least 45 frames before the melt.
- Molten costs exactly one heart and the hero stumbles off. The crust is
  safe. Molten at 2 hp is death.
- Shadow Keep places a swell, and the Frost Vault never does.

`--gif PATH` writes the capture GIF.
