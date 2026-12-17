# Tall Duskharrow (#1306 part C)

The Shadow Keep Colossus (stage index 5, the reaper) stands 32x40, not
32x32, so it towers over the hero. This change touches only the drawing: the
fight, its hitbox, poses, timers and cues are unchanged.

## Shape

- **Frames**: `bosses::reaper_tall` (quintra-assets) builds each 32x40 frame
  from the authored 32x32 one:
  - the hood and crescent (rows 0..11) are kept as drawn;
  - the robe (rows 12..23) is lengthened to 20 rows;
  - the 8-row hem stays as the bottom tile row, so the sway strip still
    joins it.
  - The head stays over the entity's hitbox, and the robe hangs 8 px lower.
- **VRAM**: bank-1 OBJ 40..59. In a Shadow Keep fight nothing else writes
  there; the large-boss art that uses it is stages 3, 4 and 7. Standing poses
  load 16 tiles each plus the shared hem at 56..59. The fold and the wisp
  load the two middle columns of all five rows and blank the outer ones.
  The swayed hem stays at bank-1 OBJ 128..131.
- **Draw**: `colossus_oam_draw` draws the reaper as a 4x5 grid with the
  bank-1 bit set. It sways the bottom row, and the hover is unchanged. When
  20 OBJ do not fit under `entity_oam_cap`, the top four rows still draw.
  The caller's 16-cell cap check and protected range are unchanged; the
  range is whatever the draw returns.
- **Banks**: `reaper_gen.c` stays in bank 15. `reaper_narrow_gen.c` moves
  from bank 26 to bank 43, because the taller frames left bank 26 under the
  256-byte floor.

## Why 40 px, not 48

A 4x6 body (24 OBJ) left the fight's own shots too few of the 40 OBJ:

| body | hostile shot-frames undrawn |
|---|---|
| 32x32 (main) | 0% |
| 32x48 | 14.5% |
| 32x40 | 1.7% |

`scripts/test_boss_shot_visibility.py` pins this for the Duskharrow, the
huge Golem and the huge Hydra. The same measurement cut the Hydra's necks
from four segments to three: 8.3% undrawn became 1.1%, against 4.8% for the
old 48x32 sprite.

## Art

The placeholder is the authored reaper, lengthened. A redraw through the
sprite-eval pipeline replaces `reaper_pose` / `reaper_tall` and keeps the
32x40 frame and its contracts: the shared hem and the narrow fold and wisp.

## Art (2026-12-15)

The shipped art comes from the sprite-eval pipeline. Renders are by gpt-image-2.6-sunburst, judged by a Claude-only panel, with cute appeal weighted 3x ("cute and chunky over accurate").
- Each piece is quantized to its boss's stage palette: 1 body, 2 outline, 3 highlight.
- Large bodies use a single-frame prompt that asks for the full pixel grid. Redrawing beside the 2x-upscaled placeholder made the model copy its coarse pixel grid.
- Parts that come in pairs (the fists, the Hydra heads) generate their second pose from the first winner, so the pair matches.
- The configs and winners live in the lane artifacts, outside the repo. The repo keeps only the quantized result: the PNG assets, or the Rust grid for the Duskharrow.
