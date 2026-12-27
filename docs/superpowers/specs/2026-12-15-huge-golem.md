# Huge Golem (#1306, part A)

The stage-6 Colossus (Golden Temple, skin 6) becomes a temple statue that
wakes up. Its torso and head are background tiles, fixed in the arena; two
big fists are sprites that slam and sweep. Layout and scale follow the Boss
Rush review mockup (`huge_golem.png`).

## Layout

- Arena: the stage-6 boss arena, 224x136 (28x17 tiles), horizontal camera.
- Torso: `GH_W` x `GH_H` tiles centred on the 224 px world, top row at tile
  row 1 (under the north wall). Placeholder art is 8x8 tiles (64x64); the
  final art is up to 10x8 (80x64).
- The core entity (`ENEMY_STONE_SENTINEL`, skin 6, the HP owner: bar, phases,
  volley, Sunfall) never moves. It sits on the sun-heart, so every shot and
  signature still starts from the statue's chest. It is not drawn.
- Fists: two 16x16 OBJ quads (8 OBJ), one each side of the torso.

## Tiles, palettes, VRAM

- Torso tiles are VRAM bank-1 BG data at ids **40..54, then 9..20, then
  55..63** (36 at most; 55..63 are the retired Colossus mural ids, used last).
  Bank 1 at these ids is free in a stage-6 arena (Riftwild and Hexa own them
  elsewhere). The art is left-right symmetric: the right half is the left
  half with the X-flip attribute, so 36 unique tiles cover 80x64.
- The torso is written straight to VRAM at the end of `room_draw_tilemap`
  (like the arena's far columns), **not** into `room_tilemap`: procgen
  parity, tile behaviour and the boss-shot wall test never see it.
- BG palette 5 = the torso ramp; BG palette 6 = the glowing core and eyes
  (a palette swap pulses them; the tiles never change). Both slots are unused
  in an arena (5 is the shop's, 6 the puzzle notes').
- Fist tiles: bank-0 OBJ 40..47 (two 4-tile poses: open, clenched), freed
  because skin 6 no longer draws the 32x32 `SPR_BOSS_BIG` body. They go up on
  the Golem's first tick, because a stage change uploads stage art after the
  room draw. OBJ palette 6 (the stage boss palette).

## State

No new WRAM (the stack reserve is at its floor). The Golem is a large boss:
`large_boss_index` points at its core, so the shot, contact, draw and bar
plumbing that already special-cases large bosses carries it. Fist state
lives in the spawn-reach queue at 646..666 (`SCRATCH_GOLEM`; 642..645 are
the arena camera's, #1317): the fists use bytes 0..9, and bytes 12..20 hold
the statue flag, its room, skin and box, the clock and the tile-load flag,
which the huge Hydra shares (`2026-12-15-huge-hydra.md`). The flood
never queues past byte 607, and the Riftwild fit maps that reach 667 never
build a dungeon room. It is rebuilt when the boss spawns.

## Fight

- Hero vs torso: while the Golem lives, the torso box blocks the hero like a
  wall (`room_player_position_clear`); shots and enemies pass. After the kill
  the statue is scenery the hero can cross, so the reward at the core is in
  reach; it is drawn as its wreck (see "After the kill").
- Shots: any player shot inside the torso box hits the core.
- Fists (each on its own timer, offset so they alternate):
  - rest beside the torso, bobbing;
  - **slam**: track the hero for a beat (shadow telegraph), rise, then drop
    on the marked spot; it lands with a shake and lies there a moment, which
    is the opening to punish (hits on a fist clank and do nothing);
  - **sweep** (from phase 2): drop to the hero's row at the arena edge and
    slide across the floor.
- Contact damage: a fist that has just landed or is sliding (#1874: not one
  on its way down, or holding still before a sweep). A resting fist is
  harmless.
- Endless descent (`bosses_beaten % 9 == 6`) gets the same fight.

## After the kill (#1443)

The statue (and the huge Hydra's coil) stays in the arena after the kill,
redrawn as a **wreck**, so it reads as destroyed by its shape, not only its
colour (Carmelo: "it's a good idea if they look ruined or killed... not just a
diff color"). `src/game/boss_wreck.c`, bank 48:

- **Art:** `assets/boss_wrecks/<boss>_wreck_left.png`, the left half (mirrored
  like the live art), from `gpt-image-2.6-sunburst` through sprite-eval
  (`tools/sprite_eval/quintra-wreck-*.yaml`, Claude judges). The Golem's:
  X eyes, a cracked chest, crumbling shoulders. The Hydra's: slumped flat,
  drooping stumps, X eyes, tongue out. `scripts/gen_boss_wreck_art.py`
  writes `src/render/boss_wreck_gen.c` (`--check` in CI and `make verify`).
- **VRAM:** the wreck's tiles go into the live body's bank-1 ids (40..54,
  9..20, 55..63; 24 of 36 each). After the kill nothing live uses them.
- **Collapse:** `large_boss_draw` starts it on the frame it finds the core
  gone (`boss_wreck_step`); `room_draw_overlays` ticks it. The live body sinks
  3 rows into the floor, one every 5 frames (only live tiles, so no cell is
  half-swapped), then the wreck is uploaded and stamped.
- **Palette:** BG 2 (`BGPAL_CRYSTAL`): the floor shade plus the boss's ramp.
  The live body's BG 5 and 6 are the HUD's (the Will meter reloads 5 after
  the kill, which turned the dead body purple on black), and the arena draws
  no crystal tiles once the kill floors the Colossus projection.
- **Redraw:** a room draw in the same arena (the Pack closing) stamps the
  finished wreck, never the live body; any room draw ends a collapse.
- **Collision:** none, as before (`GOLEM_STATUE_STANDS` needs the live core).
- Other skins that borrow the statue flag are left to their own aftermath.
- Test: `scripts/test_boss_wrecks.py` (real kill, slump, wreck cells and tile
  data, walk-through, palette 2 ownership, a Pack redraw, 600 frames on).

## Limits

- OAM: 8 fist OBJ, drawn before `oam_cap_gen_lo` (never hidden); they are
  charged cell by cell (over-counts, never under). A test pins <= 10 OBJ per
  line across a fight.
- ROM: code and data pinned to bank 42; `check_rom_layout.py` and
  `report_budget.py` before/after in the PR.

## Art

Final art goes through sprite-eval (`gpt-image-2.6-sunburst`, cute and chunky
over accurate, Claude-only judges), quantized to the palettes above and cut by
`scripts/gen_golem_huge_art.py`. Until that run is cleared the generator's
`--placeholder` mode builds the statue from the current 32x32 Golem (left
half upscaled 2x, mirrored) and the fists from its hand tiles.

## Tests

`scripts/test_huge_golem.py`: torso tiles and attributes in the arena, the
core never moves, the hero cannot enter the torso, a shot into the torso
away from the core hurts the core, a slam lands where the hero stood and
hurts (none while tracking), the fists keep moving through the half-HP
stagger, <= 10 OBJ per line. `test_colossal_golem.py` and `test_golem_pose.py`
pinned the retired moving 32x32 body and are removed. Boss Rush stays
covered by `test_boss_rush.py` and `test_rush_card.py`.

## Art (2026-12-15)

The shipped art comes from the sprite-eval pipeline. Renders are by gpt-image-2.6-sunburst, judged by a Claude-only panel, with cute appeal weighted 3x ("cute and chunky over accurate").
- Each piece is quantized to its boss's stage palette: 1 body, 2 outline, 3 highlight.
- Large bodies use a single-frame prompt that asks for the full pixel grid. Redrawing beside the 2x-upscaled placeholder made the model copy its coarse pixel grid.
- Parts that come in pairs (the fists, the Hydra heads) generate their second pose from the first winner, so the pair matches.
- The configs and winners live in the lane artifacts, outside the repo. The repo keeps only the quantized result: the PNG assets, or the Rust grid for the Duskharrow.
